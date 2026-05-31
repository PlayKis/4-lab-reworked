from __future__ import annotations

import json
import logging
import os
import sys
import uuid

import pika

logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout, force=True)
log = logging.getLogger("user-service")
from fastapi import FastAPI
from pydantic import BaseModel, EmailStr, Field


RABBIT_HOST = os.environ.get("RABBITMQ_HOST", "localhost")
RABBIT_PORT = int(os.environ.get("RABBITMQ_PORT", "5672"))
RABBIT_USER = os.environ.get("RABBITMQ_USERNAME", "guest")
RABBIT_PASS = os.environ.get("RABBITMQ_PASSWORD", "guest")

EXCHANGE_NAME = os.environ.get("USER_EXCHANGE", "user.exchange")
ROUTING_PUBLISH_KEY = "user.created"


def rabbit_connection_parameters() -> pika.ConnectionParameters:
    cred = pika.PlainCredentials(RABBIT_USER, RABBIT_PASS)
    return pika.ConnectionParameters(
        host=RABBIT_HOST,
        port=RABBIT_PORT,
        credentials=cred,
        heartbeat=600,
        blocked_connection_timeout=300,
    )


def publish_user_created_event(event: dict) -> None:
    body = json.dumps(event, ensure_ascii=False)
    connection = pika.BlockingConnection(rabbit_connection_parameters())
    try:
        channel = connection.channel()
        channel.exchange_declare(exchange=EXCHANGE_NAME, exchange_type="topic", durable=True)
        channel.basic_publish(
            exchange=EXCHANGE_NAME,
            routing_key=ROUTING_PUBLISH_KEY,
            body=body.encode("utf-8"),
            properties=pika.BasicProperties(
                content_type="application/json",
                delivery_mode=2,
            ),
        )
        log.info("Событие отправлено в RabbitMQ: exchange=%s key=%s", EXCHANGE_NAME, ROUTING_PUBLISH_KEY)
        sys.stdout.flush()
    finally:
        connection.close()


class UserCreate(BaseModel):
    name: str = Field(..., min_length=1)
    email: EmailStr


class UserOut(BaseModel):
    id: uuid.UUID
    name: str
    email: str


_users: dict[uuid.UUID, UserOut] = {}

app = FastAPI(title="user-service (Python lab)", version="1.0.0")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/users", response_model=list[UserOut])
def list_users() -> list[UserOut]:
    return list(_users.values())


@app.get("/users/{user_id}", response_model=UserOut)
def get_user(user_id: uuid.UUID) -> UserOut:
    u = _users.get(user_id)
    if not u:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Not found")
    return u


@app.post("/users", response_model=UserOut)
def create_user(payload: UserCreate) -> UserOut:
    uid = uuid.uuid4()
    user = UserOut(id=uid, name=payload.name, email=str(payload.email))
    _users[uid] = user
    publish_user_created_event(
        {
            "userId": str(uid),
            "email": user.email,
            "name": user.name,
        }
    )
    return user


# Для локального теста без uvicorn:
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("user_service:app", host="0.0.0.0", port=int(os.environ.get("PORT", "8080")), reload=False)
