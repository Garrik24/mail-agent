# -*- coding: utf-8 -*-
"""Краткосрочное in-memory хранилище файлов (PDF, вложения и др.).

Обобщение preview_store: хранит любые файлы с оригинальным именем и MIME-типом.
Работает в пределах одного процесса (tool-вызовы и HTTP-обработчик исполняются в
общем процессе uvicorn), поэтому достаточно обычного словаря с TTL — без диска.
"""
import os
import secrets
import threading
import time

TTL_SECONDS = int(os.environ.get("FILE_STORE_TTL_SECONDS", str(60 * 60)))  # 1 час
MAX_ITEMS = 100

_lock = threading.Lock()
_store: dict[str, dict] = {}  # token -> {"content": bytes, "filename": str, "mime": str, "expires": float}


def _purge_locked() -> None:
    """Удаляет просроченные записи и держит размер в пределах MAX_ITEMS.
    Вызывать только под _lock."""
    now = time.time()
    for token in [t for t, v in _store.items() if v["expires"] < now]:
        _store.pop(token, None)
    if len(_store) > MAX_ITEMS:
        oldest = sorted(_store.items(), key=lambda kv: kv[1]["expires"])
        for token, _ in oldest[: len(_store) - MAX_ITEMS]:
            _store.pop(token, None)


def save_file(content: bytes, filename: str, mime_type: str = "application/octet-stream") -> str:
    """Сохраняет файл, возвращает случайный URL-safe токен."""
    token = secrets.token_urlsafe(24)
    with _lock:
        _purge_locked()
        _store[token] = {
            "content": content,
            "filename": filename or "file",
            "mime": mime_type,
            "expires": time.time() + TTL_SECONDS,
        }
    return token


def load_file(token: str):
    """Возвращает (content, filename, mime) или None, если токен неизвестен/просрочен."""
    if not token:
        return None
    with _lock:
        _purge_locked()
        item = _store.get(token)
        if not item:
            return None
        return item["content"], item["filename"], item["mime"]
