"""MySQL connection helpers for Badge Cloud."""

from __future__ import annotations

import os
import threading
from contextlib import contextmanager
from typing import Any, Dict, Iterator, Optional

import pymysql
from pymysql.cursors import DictCursor

from config.logger import setup_logging

TAG = __name__
logger = setup_logging()

_SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "schema.sql")
_init_lock = threading.Lock()
_initialized = False


def is_database_enabled(config: Dict[str, Any]) -> bool:
    db_cfg = config.get("database") or {}
    return bool(db_cfg.get("enabled", False))


def get_database_config(config: Dict[str, Any]) -> Dict[str, Any]:
    db_cfg = dict(config.get("database") or {})
    return {
        "host": db_cfg.get("host", "127.0.0.1"),
        "port": int(db_cfg.get("port", 3306)),
        "user": db_cfg.get("user", "root"),
        "password": db_cfg.get("password", ""),
        "database": db_cfg.get("database", "badge_cloud"),
        "charset": db_cfg.get("charset", "utf8mb4"),
    }


def _connect_without_db(cfg: Dict[str, Any]) -> pymysql.connections.Connection:
    return pymysql.connect(
        host=cfg["host"],
        port=cfg["port"],
        user=cfg["user"],
        password=cfg["password"],
        charset=cfg["charset"],
        cursorclass=DictCursor,
        autocommit=True,
    )


def _connect_with_db(cfg: Dict[str, Any]) -> pymysql.connections.Connection:
    return pymysql.connect(
        host=cfg["host"],
        port=cfg["port"],
        user=cfg["user"],
        password=cfg["password"],
        database=cfg["database"],
        charset=cfg["charset"],
        cursorclass=DictCursor,
        autocommit=True,
    )


def _run_schema_sql(conn: pymysql.connections.Connection) -> None:
    with open(_SCHEMA_PATH, "r", encoding="utf-8") as f:
        sql_text = f.read()

    statements = []
    buffer = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        buffer.append(line)
        if stripped.endswith(";"):
            statements.append("\n".join(buffer))
            buffer = []

    with conn.cursor() as cursor:
        for statement in statements:
            cursor.execute(statement)


def init_database(config: Dict[str, Any]) -> bool:
    """Create database and tables if missing. Returns True on success."""
    global _initialized

    if not is_database_enabled(config):
        return False

    with _init_lock:
        if _initialized:
            return True

        cfg = get_database_config(config)
        db_name = cfg["database"]

        try:
            conn = _connect_without_db(cfg)
            try:
                with conn.cursor() as cursor:
                    cursor.execute(
                        f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                        "DEFAULT CHARACTER SET utf8mb4 "
                        "COLLATE utf8mb4_unicode_ci"
                    )
            finally:
                conn.close()

            conn = _connect_with_db(cfg)
            try:
                _run_schema_sql(conn)
            finally:
                conn.close()

            _initialized = True
            logger.bind(tag=TAG).info(
                f"Badge 数据库已就绪: {cfg['host']}:{cfg['port']}/{db_name}"
            )
            return True
        except Exception as e:
            logger.bind(tag=TAG).error(
                f"Badge 数据库初始化失败，请检查 data/.config.yaml 中 database 配置: {e}"
            )
            return False


@contextmanager
def get_connection(config: Dict[str, Any]) -> Iterator[pymysql.connections.Connection]:
    if not is_database_enabled(config):
        raise RuntimeError("database.enabled 未开启")

    cfg = get_database_config(config)
    conn = _connect_with_db(cfg)
    try:
        yield conn
    finally:
        conn.close()


def reset_init_state_for_tests() -> None:
    global _initialized
    _initialized = False
