"""用户与身份认证模块（UserService）。

负责学生/宿管员/辅导员注册、登录校验、用户信息查询与账号状态管理。
"""

import sqlite3
from datetime import datetime
from typing import List, Optional

from src.dao.database import DatabaseManager, hash_password
from src.models.entities import Counselor, DormAdmin, Student, User
from src.services.exceptions import (
    AuthenticationError,
    BusinessRuleError,
    NotFoundError,
    ValidationError,
)


class UserService:
    """用户账号与权限认证服务。"""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def _row_to_user(row: sqlite3.Row) -> User:
        """将数据库查询行转换为具体角色的用户子类实体。"""
        base = {
            "id": row["id"],
            "username": row["username"],
            "full_name": row["full_name"],
            "role": row["role"],
            "phone": row["phone"] or "",
            "status": row["status"],
            "created_at": row["created_at"],
        }
        if row["role"] == "dorm_admin":
            return DormAdmin(**base)
        if row["role"] == "counselor":
            return Counselor(**base)
        keys = row.keys()
        return Student(
            **base,
            dorm_id=row["dorm_id"] if "dorm_id" in keys else None,
            building=row["building"] if "building" in keys and row["building"] else "",
            room_no=row["room_no"] if "room_no" in keys and row["room_no"] else "",
            college=row["college"] if "college" in keys and row["college"] else "网络空间安全学院",
        )

    def register_student(
        self,
        username: str,
        password: str,
        full_name: str,
        dorm_id: int,
        phone: str = "",
        college: str = "网络空间安全学院",
    ) -> Student:
        """注册学生账号并自动绑定宿舍房间（同步更新宿舍已入住人数）。"""
        username = (username or "").strip()
        full_name = (full_name or "").strip()
        phone = (phone or "").strip()
        college = (college or "网络空间安全学院").strip()

        if len(username) < 4 or len(username) > 32:
            raise ValidationError("学号长度必须为 4~32 位字符")
        if not password or len(password) < 6:
            raise ValidationError("密码长度不能少于 6 位")
        if not full_name:
            raise ValidationError("学生姓名不能为空")

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        pwd_hash = hash_password(password)

        try:
            with self.db.get_connection() as conn:
                dorm = conn.execute(
                    "SELECT * FROM dormitories WHERE id = ?", (dorm_id,)
                ).fetchone()
                if dorm is None:
                    raise NotFoundError(f"宿舍 ID={dorm_id} 不存在")
                if dorm["status"] != "active":
                    raise BusinessRuleError("该宿舍当前处于维护状态，暂不可分配入住")
                if dorm["occupied"] >= dorm["capacity"]:
                    raise BusinessRuleError(
                        f"{dorm['building']} {dorm['room_no']} 床位已满，无法继续分配"
                    )

                cur = conn.execute(
                    """
                    INSERT INTO users (username, password_hash, full_name, role, phone, status, created_at)
                    VALUES (?, ?, ?, 'student', ?, 'active', ?)
                    """,
                    (username, pwd_hash, full_name, phone, now_str),
                )
                user_id = cur.lastrowid
                conn.execute(
                    "INSERT INTO student_profiles (user_id, dorm_id, college) VALUES (?, ?, ?)",
                    (user_id, dorm_id, college),
                )
                conn.execute(
                    "UPDATE dormitories SET occupied = occupied + 1 WHERE id = ?",
                    (dorm_id,),
                )
                row = conn.execute(
                    """
                    SELECT u.*, sp.dorm_id, sp.college, d.building, d.room_no
                    FROM users u
                    LEFT JOIN student_profiles sp ON u.id = sp.user_id
                    LEFT JOIN dormitories d ON sp.dorm_id = d.id
                    WHERE u.id = ?
                    """,
                    (user_id,),
                ).fetchone()
        except sqlite3.IntegrityError as exc:
            raise BusinessRuleError(f"学号 '{username}' 已被注册") from exc

        return self._row_to_user(row)  # type: ignore[return-value]

    def authenticate(self, username: str, password: str) -> User:
        """校验账号和密码，成功返回对应角色实体。"""
        username = (username or "").strip()
        if not username or not password:
            raise AuthenticationError("账号和密码不能为空")

        with self.db.get_connection() as conn:
            row = conn.execute(
                """
                SELECT u.*, sp.dorm_id, sp.college, d.building, d.room_no
                FROM users u
                LEFT JOIN student_profiles sp ON u.id = sp.user_id
                LEFT JOIN dormitories d ON sp.dorm_id = d.id
                WHERE u.username = ?
                """,
                (username,),
            ).fetchone()

        if row is None or row["password_hash"] != hash_password(password):
            raise AuthenticationError("账号或密码错误")
        if row["status"] != "active":
            raise AuthenticationError("账号已被冻结，请联系宿管员或辅导员")

        return self._row_to_user(row)

    def get_user_by_id(self, user_id: int) -> User:
        """按主键 ID 查询用户及其住宿档案。"""
        with self.db.get_connection() as conn:
            row = conn.execute(
                """
                SELECT u.*, sp.dorm_id, sp.college, d.building, d.room_no
                FROM users u
                LEFT JOIN student_profiles sp ON u.id = sp.user_id
                LEFT JOIN dormitories d ON sp.dorm_id = d.id
                WHERE u.id = ?
                """,
                (user_id,),
            ).fetchone()
        if row is None:
            raise NotFoundError(f"用户 ID={user_id} 不存在")
        return self._row_to_user(row)

    def get_student_by_username(self, username: str) -> Student:
        """按学号检索学生信息（供宿管登记晚归时快速定位）。"""
        with self.db.get_connection() as conn:
            row = conn.execute(
                """
                SELECT u.*, sp.dorm_id, sp.college, d.building, d.room_no
                FROM users u
                JOIN student_profiles sp ON u.id = sp.user_id
                JOIN dormitories d ON sp.dorm_id = d.id
                WHERE u.username = ? AND u.role = 'student'
                """,
                ((username or "").strip(),),
            ).fetchone()
        if row is None:
            raise NotFoundError(f"未找到学号为 '{username}' 的住宿学生")
        return self._row_to_user(row)  # type: ignore[return-value]

    def list_students(self, keyword: str = "", building: str = "") -> List[Student]:
        """检索在校住宿学生列表，支持按学号/姓名关键字及楼栋筛选。"""
        sql = """
            SELECT u.*, sp.dorm_id, sp.college, d.building, d.room_no
            FROM users u
            JOIN student_profiles sp ON u.id = sp.user_id
            JOIN dormitories d ON sp.dorm_id = d.id
            WHERE u.role = 'student'
        """
        params: list = []
        kw = (keyword or "").strip()
        if kw:
            like = f"%{kw}%"
            sql += " AND (u.username LIKE ? OR u.full_name LIKE ? OR d.room_no LIKE ?)"
            params.extend([like, like, like])
        bld = (building or "").strip()
        if bld:
            sql += " AND d.building = ?"
            params.append(bld)
        sql += " ORDER BY u.id ASC"

        with self.db.get_connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_user(r) for r in rows]  # type: ignore[misc]

    def set_user_status(self, user_id: int, status: str) -> User:
        """启用或冻结用户账号。"""
        if status not in ("active", "frozen"):
            raise ValidationError("账号状态仅支持 active 或 frozen")
        with self.db.get_connection() as conn:
            cur = conn.execute(
                "UPDATE users SET status = ? WHERE id = ?", (status, user_id)
            )
            if cur.rowcount == 0:
                raise NotFoundError(f"用户 ID={user_id} 不存在")
        return self.get_user_by_id(user_id)
