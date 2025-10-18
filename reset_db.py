#!/usr/bin/env python3
"""
Отдельный скрипт для сброса базы данных
Можно запустить независимо от основного приложения
"""

import os
import sys
from datetime import datetime, timezone
from sqlalchemy import create_engine, text
from passlib.context import CryptContext

# Импортируем модели из main.py
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

def reset_database():
    """Сбрасывает базу данных и создает новую структуру"""
    
    # Настройки базы данных (должны совпадать с main.py)
    SQLALCHEMY_DATABASE_URL = "sqlite:///./timers.db"
    engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
    
    print("🔄 Начинаем сброс базы данных...")
    
    # Удаляем существующую базу данных
    db_path = "timers.db"
    if os.path.exists(db_path):
        print(f"📁 Удаляем существующую базу данных: {db_path}")
        os.remove(db_path)
    
    # Создаем новую базу данных
    print("🏗️ Создаем новую структуру базы данных...")
    
    with engine.connect() as conn:
        # Создаем таблицу users
        conn.execute(text('''
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username VARCHAR UNIQUE NOT NULL,
                hashed_password VARCHAR NOT NULL,
                is_admin BOOLEAN DEFAULT 0,
                color VARCHAR DEFAULT '#3B82F6'
            )
        '''))
        
        # Создаем таблицу timers с полем created_at
        conn.execute(text('''
            CREATE TABLE timers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title VARCHAR NOT NULL,
                timer_type VARCHAR NOT NULL,
                target_datetime DATETIME,
                start_datetime DATETIME,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                is_common BOOLEAN DEFAULT 0,
                owner_id INTEGER,
                FOREIGN KEY (owner_id) REFERENCES users (id)
            )
        '''))
        
        # Создаем индексы
        conn.execute(text('CREATE INDEX ix_users_username ON users (username)'))
        conn.execute(text('CREATE INDEX ix_timers_owner_id ON timers (owner_id)'))
        conn.execute(text('CREATE INDEX ix_timers_created_at ON timers (created_at)'))
        
        # Создаем админа по умолчанию
        pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
        admin_password = pwd_context.hash("admin123")
        
        conn.execute(text('''
            INSERT INTO users (username, hashed_password, is_admin, color)
            VALUES (?, ?, ?, ?)
        '''), ("admin", admin_password, True, "#EF4444"))
        
        conn.commit()
    
    print("✅ База данных успешно сброшена и пересоздана!")
    print("📊 Созданы таблицы:")
    print("   - users (с полями: id, username, hashed_password, is_admin, color)")
    print("   - timers (с полями: id, title, timer_type, target_datetime, start_datetime, created_at, is_common, owner_id)")
    print("👤 Создан пользователь-админ:")
    print("   - Логин: admin")
    print("   - Пароль: admin123")
    print("   - Цвет: красный (#EF4444)")
    print("\n🚀 Теперь можно запускать основное приложение!")

if __name__ == "__main__":
    try:
        reset_database()
    except Exception as e:
        print(f"❌ Ошибка при сбросе базы данных: {e}")
        sys.exit(1)
