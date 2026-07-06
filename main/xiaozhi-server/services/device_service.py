"""Device registration and lookup by device_sn (WebSocket device-id)."""

from __future__ import annotations

from typing import Any, Dict, Optional
from urllib.parse import unquote

from config.logger import setup_logging
from database.mysql import get_connection, init_database, is_database_enabled

TAG = __name__
logger = setup_logging()


def normalize_device_sn(device_sn: Optional[str]) -> str:
    """Normalize MAC / device-id from WebSocket headers."""
    if not device_sn:
        return ""
    text = unquote(str(device_sn).strip())
    return text.upper()


class DeviceService:
    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def ensure_ready(self) -> bool:
        if not is_database_enabled(self.config):
            return False
        return init_database(self.config)

    def get_or_create_by_sn(self, device_sn: Optional[str]) -> Optional[Dict[str, Any]]:
        normalized = normalize_device_sn(device_sn)
        if not normalized:
            logger.bind(tag=TAG).warning("device_sn 为空，跳过设备注册")
            return None

        if not self.ensure_ready():
            return None

        with get_connection(self.config) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT id, device_sn, user_id, created_at "
                    "FROM devices WHERE device_sn = %s LIMIT 1",
                    (normalized,),
                )
                row = cursor.fetchone()
                if row:
                    logger.bind(tag=TAG).debug(
                        f"设备已存在: id={row['id']} sn={row['device_sn']}"
                    )
                    return row

                cursor.execute(
                    "INSERT INTO devices (device_sn, user_id) VALUES (%s, NULL)",
                    (normalized,),
                )
                device_id = cursor.lastrowid
                cursor.execute(
                    "SELECT id, device_sn, user_id, created_at "
                    "FROM devices WHERE id = %s LIMIT 1",
                    (device_id,),
                )
                row = cursor.fetchone()
                logger.bind(tag=TAG).info(
                    f"新设备已注册: id={row['id']} sn={row['device_sn']}"
                )
                return row
