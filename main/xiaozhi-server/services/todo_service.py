"""Todo CRUD for Badge Cloud. list_index maps to today's visible todos on device."""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

from config.logger import setup_logging
from database.mysql import get_connection, init_database, is_database_enabled
from services.device_service import DeviceService

TAG = __name__
logger = setup_logging()


class TodoService:
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.device_service = DeviceService(config)

    def ensure_ready(self) -> bool:
        if not is_database_enabled(self.config):
            return False
        return init_database(self.config)

    def _resolve_device_id(self, device_sn: Optional[str]) -> Optional[int]:
        device = self.device_service.get_or_create_by_sn(device_sn)
        if not device:
            return None
        return int(device["id"])

    @staticmethod
    def _today() -> str:
        return date.today().isoformat()

    def _fetch_visible(
        self, cursor, device_id: int, todo_date: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Today's pending + completed todos (deleted excluded), ordered by id."""
        if todo_date is None:
            todo_date = self._today()
        cursor.execute(
            "SELECT id, content, date, time, status FROM todos "
            "WHERE device_id = %s AND date = %s "
            "AND status IN ('pending', 'completed') "
            "ORDER BY id ASC",
            (device_id, todo_date),
        )
        return list(cursor.fetchall())

    def _resolve_todo_by_list_index(
        self, visible_rows: List[Dict[str, Any]], list_index: int
    ) -> Optional[Dict[str, Any]]:
        if list_index < 1 or list_index > len(visible_rows):
            return None
        return visible_rows[list_index - 1]

    def handle_update(
        self, device_sn: Optional[str], payload: Dict[str, Any]
    ) -> None:
        """Persist todo_update JSON to database. Does not modify the payload."""
        if payload.get("type") != "todo_update":
            return

        if not self.ensure_ready():
            logger.bind(tag=TAG).warning("数据库未就绪，跳过 todo 持久化")
            return

        device_id = self._resolve_device_id(device_sn)
        if device_id is None:
            logger.bind(tag=TAG).warning("无法解析设备，跳过 todo 持久化")
            return

        action = payload.get("action")
        try:
            if action == "add":
                self._handle_add(device_id, payload)
            elif action == "complete":
                self._handle_complete(device_id, payload)
            elif action == "delete":
                self._handle_delete(device_id, payload)
        except Exception as e:
            logger.bind(tag=TAG).error(f"todo 持久化失败: {e}")

    def _handle_add(self, device_id: int, payload: Dict[str, Any]) -> None:
        content = (payload.get("content") or "").strip()
        if not content:
            raise ValueError("add 待办 content 不能为空")

        todo_date = payload.get("date")
        todo_time = payload.get("time")

        with get_connection(self.config) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO todos "
                    "(device_id, user_id, meeting_id, content, date, time, status) "
                    "VALUES (%s, NULL, NULL, %s, %s, %s, 'pending')",
                    (device_id, content, todo_date, todo_time),
                )
                todo_id = int(cursor.lastrowid)

        logger.bind(tag=TAG).info(
            f"新增待办: device_id={device_id} todo_id={todo_id} content={content}"
        )

    def _handle_complete(self, device_id: int, payload: Dict[str, Any]) -> None:
        list_index = int(payload.get("id") or 0)
        if list_index < 1:
            raise ValueError("complete 需要有效的 list_index (id >= 1)")

        with get_connection(self.config) as conn:
            with conn.cursor() as cursor:
                visible_rows = self._fetch_visible(cursor, device_id)
                target = self._resolve_todo_by_list_index(visible_rows, list_index)
                if target is None:
                    raise ValueError(f"待办序号不存在: {list_index}")

                todo_id = int(target["id"])
                cursor.execute(
                    "UPDATE todos SET status = 'completed' "
                    "WHERE id = %s AND device_id = %s AND status = 'pending'",
                    (todo_id, device_id),
                )
                if cursor.rowcount == 0 and target.get("status") == "completed":
                    logger.bind(tag=TAG).debug(
                        f"待办已是 completed，跳过: todo_id={todo_id}"
                    )

        logger.bind(tag=TAG).info(
            f"完成待办: date={self._today()} device_id={device_id} "
            f"list_index={list_index} todo_id={todo_id}"
        )

    def _handle_delete(self, device_id: int, payload: Dict[str, Any]) -> None:
        list_index = int(payload.get("id") or 0)
        if list_index < 1:
            raise ValueError("delete 需要有效的 list_index (id >= 1)")

        with get_connection(self.config) as conn:
            with conn.cursor() as cursor:
                visible_rows = self._fetch_visible(cursor, device_id)
                target = self._resolve_todo_by_list_index(visible_rows, list_index)
                if target is None:
                    raise ValueError(f"待办序号不存在: {list_index}")

                todo_id = int(target["id"])
                cursor.execute(
                    "UPDATE todos SET status = 'deleted' "
                    "WHERE id = %s AND device_id = %s "
                    "AND status IN ('pending', 'completed')",
                    (todo_id, device_id),
                )

        logger.bind(tag=TAG).info(
            f"删除待办: date={self._today()} device_id={device_id} "
            f"list_index={list_index} todo_id={todo_id}"
        )
