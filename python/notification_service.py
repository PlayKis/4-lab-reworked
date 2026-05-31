
from __future__ import annotations

import json
import logging
import os
import sys

import pika

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(message)s",
    stream=sys.stdout,
    force=True,
)
log = logging.getLogger("notification")

RABBIT_HOST = os.environ.get("RABBITMQ_HOST", "localhost")
RABBIT_PORT = int(os.environ.get("RABBITMQ_PORT", "5672"))
RABBIT_USER = os.environ.get("RABBITMQ_USERNAME", "guest")
RABBIT_PASS = os.environ.get("RABBITMQ_PASSWORD", "guest")

QUEUE_NAME = os.environ.get("USER_QUEUE", "user.events")
EXCHANGE_NAME = os.environ.get("USER_EXCHANGE", "user.exchange")
ROUTING_BINDING_PATTERN = os.environ.get("USER_ROUTING_KEY", "user.#")


def setup_channel(connection: pika.BlockingConnection) -> pika.adapters.blocking_channel.BlockingChannel:
    channel = connection.channel()
    channel.exchange_declare(exchange=EXCHANGE_NAME, exchange_type="topic", durable=True)
    channel.queue_declare(queue=QUEUE_NAME, durable=True)
    channel.queue_bind(
        exchange=EXCHANGE_NAME,
        queue=QUEUE_NAME,
        routing_key=ROUTING_BINDING_PATTERN,
    )
    return channel


def on_message(
    channel: pika.adapters.blocking_channel.BlockingChannel,
    method: pika.spec.Basic.Deliver,
    properties: pika.spec.BasicProperties,
    body: bytes,
) -> None:
    try:
        data = json.loads(body.decode("utf-8"))
    except json.JSONDecodeError:
        log.error("Не JSON: %r", body)
        channel.basic_nack(method.delivery_tag, requeue=False)
        return
    user_id = data.get("userId", data.get("id"))
    email = data.get("email")
    name = data.get("name")
    log.info("Новый пользователь: id=%s email=%s name=%s", user_id, email, name)
    sys.stdout.flush()
    channel.basic_ack(method.delivery_tag)


def main() -> None:
    credentials = pika.PlainCredentials(RABBIT_USER, RABBIT_PASS)
    params = pika.ConnectionParameters(
        host=RABBIT_HOST,
        port=RABBIT_PORT,
        credentials=credentials,
        heartbeat=600,
        blocked_connection_timeout=300,
    )
    log.info("Подключение к RabbitMQ %s:%s, очередь %s", RABBIT_HOST, RABBIT_PORT, QUEUE_NAME)
    connection = pika.BlockingConnection(params)
    channel = setup_channel(connection)
    q = channel.queue_declare(queue=QUEUE_NAME, durable=True, passive=True)
    log.info(
        "Готов. Сообщений в очереди: %s. Создайте пользователя: POST http://127.0.0.1:8080/users",
        q.method.message_count,
    )
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(queue=QUEUE_NAME, on_message_callback=on_message)
    log.info("Ожидание событий. Ctrl+C для выхода.")
    sys.stdout.flush()
    try:
        channel.start_consuming()
    except KeyboardInterrupt:
        log.info("Остановка.")
        channel.stop_consuming()
        connection.close()


if __name__ == "__main__":
    main()
