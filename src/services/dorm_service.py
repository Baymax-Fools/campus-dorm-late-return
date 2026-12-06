"""宿舍与住宿档案模块（DormService）。

负责宿舍楼栋与房间档案管理、床位容量维护及学生宿舍分配校验。
"""

import sqlite3
from typing import List

from src.dao.database import DatabaseManager
from src.models.entities import Dormitory
from src.services.exceptions import (
    BusinessRuleError,
    NotFoundError,
    ValidationError,
)


class DormService:
    """宿舍楼栋与房间档案管理服务。"""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def _row_to_dorm(row: sqlite3.Row) -> Dormitory:
        """将数据库行映射为 Dormitory 实体。"""
        return Dormitory(
            id=row["id"],
            building=row["building"],
            room_no=row["room_no"],
            capacity=row["capacity"],
            occupied=row["occupied"],
            manager_name=row["manager_name"],
            status=row["status"],
        )

    def add_dormitory(
        self,
        building: str,
        room_no: str,
        capacity: int = 4,
        manager_name: str = "李宿管",
    ) -> Dormitory:
        """新增宿舍房间档案。"""
        building = (building or "").strip()
        room_no = (room_no or "").strip()
        manager_name = (manager_name or "值班宿管").strip()

        if not building or not room_no:
            raise ValidationError("宿舍楼栋与房间号均为必填项")
        if not isinstance(capacity, int) or capacity <= 0 or capacity > 12:
            raise ValidationError("宿舍床位容量必须为 1~12 的整数")

        try:
            with self.db.get_connection() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO dormitories (building, room_no, capacity, occupied, manager_name, status)
                    VALUES (?, ?, ?, 0, ?, 'active')
                    """,
                    (building, room_no, capacity, manager_name),
                )
                row = conn.execute(
                    "SELECT * FROM dormitories WHERE id = ?", (cur.lastrowid,)
                ).fetchone()
        except sqlite3.IntegrityError as exc:
            raise BusinessRuleError(f"宿舍 '{building} {room_no}' 已存在") from exc

        return self._row_to_dorm(row)

    def get_dorm_by_id(self, dorm_id: int) -> Dormitory:
        """按 ID 查询单间宿舍档案。"""
        with self.db.get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM dormitories WHERE id = ?", (dorm_id,)
            ).fetchone()
        if row is None:
            raise NotFoundError(f"宿舍 ID={dorm_id} 不存在")
        return self._row_to_dorm(row)

    def list_dormitories(self, building: str = "") -> List[Dormitory]:
        """查询宿舍列表，可按楼栋筛选。"""
        with self.db.get_connection() as conn:
            if (building or "").strip():
                rows = conn.execute(
                    "SELECT * FROM dormitories WHERE building = ? ORDER BY building, room_no",
                    (building.strip(),),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM dormitories ORDER BY building, room_no"
                ).fetchall()
        return [self._row_to_dorm(r) for r in rows]

    def list_buildings(self) -> List[str]:
        """获取系统内所有不重复的宿舍楼栋名称。"""
        with self.db.get_connection() as conn:
            rows = conn.execute(
                "SELECT DISTINCT building FROM dormitories ORDER BY building"
            ).fetchall()
        return [r["building"] for r in rows]

    def update_dormitory(
        self,
        dorm_id: int,
        capacity: int | None = None,
        manager_name: str | None = None,
        status: str | None = None,
    ) -> Dormitory:
        """更新宿舍容量、负责宿管或运行状态。"""
        existing = self.get_dorm_by_id(dorm_id)
        new_capacity = existing.capacity if capacity is None else capacity
        if not isinstance(new_capacity, int) or new_capacity < existing.occupied:
            raise ValidationError(
                f"床位容量不能小于当前已入住人数（{existing.occupied}）"
            )
        new_status = existing.status if status is None else status
        if new_status not in ("active", "maintenance"):
            raise ValidationError("宿舍状态仅支持 active 或 maintenance")

        with self.db.get_connection() as conn:
            conn.execute(
                """
                UPDATE dormitories
                SET capacity = ?, manager_name = ?, status = ?
                WHERE id = ?
                """,
                (
                    new_capacity,
                    (manager_name or existing.manager_name).strip(),
                    new_status,
                    dorm_id,
                ),
            )
            row = conn.execute(
                "SELECT * FROM dormitories WHERE id = ?", (dorm_id,)
            ).fetchone()
        return self._row_to_dorm(row)
