import time
import uuid
from fastapi import FastAPI, Response, HTTPException
from pydantic import BaseModel
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

app = FastAPI(title="User Service API")

# --- 1. ОБЪЯВЛЕНИЕ МЕТРИК ---
# Counter метрика - сколько всего было создано пользователей
USERS_CREATED_TOTAL = Counter(
    'users_new_total', 
    'Total number of created users'
)

# Histogram метрика - сколько времени обрабатывался запрос (с лейблом method)
API_USER_REQ_DURATION = Histogram(
    'api_user_request_duration_seconds', 
    'Duration of API user requests', 
    ['method']
)

# Модели (DTO)
class UserCreateDTO(BaseModel):
    name: str
    email: str

# Фейковая БД для хранения пользователей
fake_db = {}

# --- 2. ЭНДПОИНТ ДЛЯ PROMETHEUS ---
@app.get("/metrics", tags=["Observability"])
def get_metrics():
    """Эндпоинт, который будет опрашивать Prometheus"""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

# --- 3. ЭНДПОИНТЫ API ---
@app.get("/users", tags=["Users"])
def get_users():
    start_time = time.time()
    
    users = list(fake_db.values())
    
    # Записываем время выполнения с тегом GET
    API_USER_REQ_DURATION.labels(method='get').observe(time.time() - start_time)
    return users

@app.post("/users", tags=["Users"])
def create_user(user: UserCreateDTO):
    start_time = time.time()
    
    user_id = str(uuid.uuid4())
    new_user = {"id": user_id, "name": user.name, "email": user.email}
    fake_db[user_id] = new_user
    
    # Увеличиваем каунтер созданных пользователей
    USERS_CREATED_TOTAL.inc()
    
    # Записываем время выполнения с тегом POST
    API_USER_REQ_DURATION.labels(method='post').observe(time.time() - start_time)
    return new_user