#!/usr/bin/env python3
"""
Скрипт для генерации безопасных секретных ключей
"""

import secrets
import string

def generate_secret_key(length=32):
    """Генерирует безопасный секретный ключ"""
    return secrets.token_urlsafe(length)

def generate_csrf_key(length=32):
    """Генерирует отдельный ключ для CSRF"""
    return secrets.token_urlsafe(length)

def generate_password(length=16):
    """Генерирует безопасный пароль"""
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    return ''.join(secrets.choice(alphabet) for _ in range(length))

if __name__ == "__main__":
    print("🔐 Генерация безопасных ключей:")
    print()
    
    secret_key = generate_secret_key(32)
    csrf_key = generate_csrf_key(32)
    admin_password = generate_password(16)
    
    print(f"SECRET_KEY={secret_key}")
    print(f"CSRF_SECRET_KEY={csrf_key}")
    print(f"ADMIN_PASSWORD={admin_password}")
    print()
    print("📝 Добавьте эти ключи в переменные окружения или .env файл")
    print("⚠️  НЕ ДЕЛИТЕСЬ этими ключами и НЕ коммитьте их в git!")
