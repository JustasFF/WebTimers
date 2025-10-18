from fastapi import FastAPI, Depends, HTTPException, Request, Response, Form
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import create_engine, Column, Integer, String, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import sessionmaker, Session, relationship
from passlib.context import CryptContext
from jose import JWTError, jwt
from datetime import datetime, timedelta, timezone
from typing import Optional
import os
import secrets
from itsdangerous import URLSafeTimedSerializer

# Настройки безопасности
SECRET_KEY = os.getenv("SECRET_KEY", secrets.token_urlsafe(32))
CSRF_SECRET_KEY = os.getenv("CSRF_SECRET_KEY", secrets.token_urlsafe(32))

# Настройки JWT
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_DAYS = int(os.getenv("ACCESS_TOKEN_EXPIRE_DAYS", "30"))

# Настройки сервера
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8002"))
csrf_serializer = URLSafeTimedSerializer(CSRF_SECRET_KEY)

# Инициализация crypt context
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# База данных
SQLALCHEMY_DATABASE_URL = "sqlite:///./timers.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Функция для пересоздания таблиц с новой структурой
def recreate_tables():
    """Пересоздает таблицы с правильной структурой"""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    print("✅ Таблицы пересозданы с новой структурой")

# Модели (ваш существующий код)
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    is_admin = Column(Boolean, default=False)
    color = Column(String, default="#3B82F6")
    timers = relationship("Timer", back_populates="owner")

class Timer(Base):
    __tablename__ = "timers"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String)
    timer_type = Column(String)
    target_datetime = Column(DateTime, nullable=True)
    start_datetime = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    is_common = Column(Boolean, default=False)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    owner = relationship("User", back_populates="timers")

Base.metadata.create_all(bind=engine)

# Инициализация админа
def init_admin():
    db = SessionLocal()
    try:
        admin = db.query(User).filter(User.username == "admin").first()
        if not admin:
            admin = User(
                username="admin",
                hashed_password=pwd_context.hash("admin123"),
                is_admin=True,
                color="#EF4444"
            )
            db.add(admin)
            db.commit()
            print("✅ Админ пользователь создан")
    except Exception as e:
        print(f"❌ Ошибка создания админа: {e}")
        db.rollback()
    finally:
        db.close()

init_admin()

# FastAPI приложение с root_path
app = FastAPI(root_path="/timers")
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# Глобальный обработчик ошибок
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Глобальный обработчик необработанных исключений"""
    print(f"❌ Необработанная ошибка: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Внутренняя ошибка сервера"}
    )

# Dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# JWT функции (ваш существующий код)
def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=ACCESS_TOKEN_EXPIRE_DAYS)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def get_current_user(request: Request, db: Session = Depends(get_db)) -> Optional[User]:
    token = request.cookies.get("access_token")
    if not token:
        return None
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            return None
        user = db.query(User).filter(User.username == username).first()
        return user
    except JWTError:
        return None

# Вспомогательная функция для получения базового URL
def get_base_url(request: Request):
    return request.scope.get("root_path", "") or "/timers"

# CSRF функции
def generate_csrf_token() -> str:
    """Генерирует CSRF токен"""
    return csrf_serializer.dumps(secrets.token_urlsafe(32))

def validate_csrf_token(token: str) -> bool:
    """Проверяет CSRF токен"""
    try:
        csrf_serializer.loads(token, max_age=3600)  # Токен действителен 1 час
        return True
    except:
        return False

# Функция для получения таймеров (устраняет дублирование кода)
def get_timers_for_user(current_user: Optional[User], request: Request, db: Session):
    """Получает таймеры в зависимости от пользователя"""
    if current_user:
        if current_user.is_admin:
            return db.query(Timer).all()
        else:
            return db.query(Timer).filter(
                (Timer.is_common == True) | (Timer.owner_id == current_user.id)
            ).all()
    else:
        # Для неавторизованных пользователей
        last_user_token = request.cookies.get("last_user_token")
        if last_user_token:
            try:
                payload = jwt.decode(last_user_token, SECRET_KEY, algorithms=[ALGORITHM])
                username = payload.get("sub")
                last_user = db.query(User).filter(User.username == username).first()
                if last_user:
                    return db.query(Timer).filter(
                        (Timer.is_common == True) | (Timer.owner_id == last_user.id)
                    ).all()
                else:
                    return db.query(Timer).filter(Timer.is_common == True).all()
            except JWTError:
                return db.query(Timer).filter(Timer.is_common == True).all()
        else:
            return db.query(Timer).filter(Timer.is_common == True).all()

# Функция для определения прав на удаление (устраняет дублирование кода)
def can_user_delete_timer(current_user: Optional[User], timer: Timer) -> bool:
    """Определяет, может ли пользователь удалить таймер"""
    if not current_user:
        return False
    
    if current_user.is_admin:
        return True
    
    if timer.owner_id == current_user.id:
        return True
    
    return False

# Маршруты
# Главный маршрут
@app.get("/", response_class=HTMLResponse)
async def index(request: Request, db: Session = Depends(get_db)):
    base_url = get_base_url(request)
    current_user = get_current_user(request, db)

    # Получаем таймеры в зависимости от пользователя
    timers = get_timers_for_user(current_user, request, db)

    # Генерируем CSRF токен
    csrf_token = generate_csrf_token()
    
    return templates.TemplateResponse("index.html", {
        "request": request,
        "timers": timers,
        "current_user": current_user,
        "base_url": base_url,
        "favicon": f"{base_url}/static/timers-favicon.ico",  # ✅ Исправленный путь
        "csrf_token": csrf_token
    })

@app.post("/login")
async def login(
        request: Request,
        username: str = Form(...),
        password: str = Form(...),
        csrf_token: str = Form(...),
        db: Session = Depends(get_db)
):
    # Проверяем CSRF токен
    if not validate_csrf_token(csrf_token):
        raise HTTPException(status_code=403, detail="Недействительный CSRF токен")
    user = db.query(User).filter(User.username == username).first()
    if not user or not pwd_context.verify(password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Неверный логин или пароль")

    access_token = create_access_token(data={"sub": user.username})
    
    # Используем base_url для редиректа
    base_url = get_base_url(request)
    response = RedirectResponse(url=f"{base_url}/", status_code=303)
    response.set_cookie(key="access_token", value=access_token, httponly=True, max_age=30 * 24 * 60 * 60)
    response.set_cookie(key="last_user_token", value=access_token, httponly=True, max_age=365 * 24 * 60 * 60)
    return response

@app.get("/logout")
async def logout(request: Request):
    base_url = get_base_url(request)
    response = RedirectResponse(url=f"{base_url}/", status_code=303)
    response.delete_cookie(key="access_token")
    return response

# Остальные маршруты аналогично исправьте...
@app.post("/create-timer")
async def create_timer(
        request: Request,
        title: str = Form(...),
        timer_type: str = Form(...),
        target_datetime: Optional[str] = Form(None),
        is_common: bool = Form(False),
        csrf_token: str = Form(...),
        db: Session = Depends(get_db)
):
    # Проверяем CSRF токен
    if not validate_csrf_token(csrf_token):
        raise HTTPException(status_code=403, detail="Недействительный CSRF токен")
    current_user = get_current_user(request, db)
    if not current_user:
        raise HTTPException(status_code=401, detail="Требуется авторизация")

    timer = Timer(
        title=title,
        timer_type=timer_type,
        is_common=is_common,
        owner_id=current_user.id
    )

    if timer_type == "countdown" and target_datetime:
        # Парсим дату и конвертируем в UTC для хранения
        try:
            # Если дата содержит информацию о часовом поясе, используем её
            if 'T' in target_datetime and ('+' in target_datetime or 'Z' in target_datetime):
                dt = datetime.fromisoformat(target_datetime.replace('Z', '+00:00'))
            else:
                # Если часовой пояс не указан, считаем что это уже UTC время
                # (JavaScript конвертирует локальное время в UTC перед отправкой)
                dt = datetime.fromisoformat(target_datetime)
            
            # Убеждаемся что дата в UTC
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            else:
                dt = dt.astimezone(timezone.utc)
            
            timer.target_datetime = dt.replace(tzinfo=None)  # Сохраняем как naive UTC
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"Неверный формат даты и времени: {str(e)}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Ошибка обработки даты: {str(e)}")
    elif timer_type == "elapsed":
        timer.start_datetime = datetime.now(timezone.utc)

    try:
        db.add(timer)
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Ошибка сохранения таймера: {str(e)}")

    base_url = get_base_url(request)
    return RedirectResponse(url=f"{base_url}/", status_code=303)

@app.post("/delete-timer/{timer_id}")
async def delete_timer(
        request: Request,
        timer_id: int,
        csrf_token: str = Form(...),
        db: Session = Depends(get_db)
):
    # Проверяем CSRF токен
    if not validate_csrf_token(csrf_token):
        raise HTTPException(status_code=403, detail="Недействительный CSRF токен")
    current_user = get_current_user(request, db)
    if not current_user:
        raise HTTPException(status_code=401, detail="Требуется авторизация")

    timer = db.query(Timer).filter(Timer.id == timer_id).first()
    if not timer:
        raise HTTPException(status_code=404, detail="Таймер не найден")

    if not current_user.is_admin and timer.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="Нет прав на удаление")

    try:
        db.delete(timer)
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Ошибка удаления таймера: {str(e)}")

    base_url = get_base_url(request)
    return RedirectResponse(url=f"{base_url}/", status_code=303)

@app.post("/create-user")
async def create_user(
        request: Request,
        new_username: str = Form(...),
        new_password: str = Form(...),
        user_color: str = Form("#3B82F6"),
        csrf_token: str = Form(...),
        db: Session = Depends(get_db)
):
    # Проверяем CSRF токен
    if not validate_csrf_token(csrf_token):
        raise HTTPException(status_code=403, detail="Недействительный CSRF токен")
    current_user = get_current_user(request, db)
    if not current_user or not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Только админ может создавать пользователей")

    existing_user = db.query(User).filter(User.username == new_username).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Пользователь уже существует")

    new_user = User(
        username=new_username,
        hashed_password=pwd_context.hash(new_password),
        is_admin=False,
        color=user_color
    )
    try:
        db.add(new_user)
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Ошибка создания пользователя: {str(e)}")

    base_url = get_base_url(request)
    return RedirectResponse(url=f"{base_url}/", status_code=303)

@app.get("/api/timers")
async def get_timers(request: Request, db: Session = Depends(get_db)):
    try:
        current_user = get_current_user(request, db)

        # Получаем таймеры в зависимости от пользователя
        timers = get_timers_for_user(current_user, request, db)

        result = []
        for timer in timers:
            # Определяем права на удаление
            can_delete = can_user_delete_timer(current_user, timer)
        
            timer_data = {
                "id": timer.id,
                "title": timer.title,
                "timer_type": timer.timer_type,
                "is_common": timer.is_common,
                "created_at": timer.created_at.isoformat(),
                "can_delete": can_delete,
                "owner_username": timer.owner.username if timer.owner else "Общий",
                "owner_color": timer.owner.color if timer.owner else "#6B7280"
            }

            if timer.timer_type == "countdown" and timer.target_datetime:
                # Отправляем дату как UTC с явным указанием часового пояса
                utc_dt = timer.target_datetime.replace(tzinfo=timezone.utc)
                timer_data["target_datetime"] = utc_dt.isoformat()
            elif timer.timer_type == "elapsed" and timer.start_datetime:
                timer_data["start_datetime"] = timer.start_datetime.isoformat()

            result.append(timer_data)

        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ошибка получения таймеров: {str(e)}")

if __name__ == "__main__":
    import sys
    
    # Если передан аргумент --reset-db, пересоздаем таблицы
    if len(sys.argv) > 1 and sys.argv[1] == "--reset-db":
        print("🔄 Пересоздание таблиц базы данных...")
        recreate_tables()
        print("✅ Готово! Теперь можно запускать сервер.")
        sys.exit(0)
    
    # Обычный запуск сервера
    import uvicorn
    uvicorn.run(app, host=HOST, port=PORT)