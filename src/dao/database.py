"""SQLite 数据库连接管理与 3NF 表结构初始化模块。

数据库设计严格遵循第三范式（3NF）：
1. users（用户表）：存储学生、宿管员、辅导员账号与口令哈希；
2. dormitories（宿舍档案表）：存储楼栋、房号、床位数与入住数；
3. student_profiles（学生住宿档案表）：将学生与宿舍部屋解耦关联，消除传递依赖；
4. late_records（晚归与报备记录表）：记录每次晚归/未归/提前报备及审批申诉全流程。
"""

import hashlib
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Iterator

from config import DEFAULT_DB_PATH


def hash_password(password: str, salt: str = "jnu_dorm_2026") -> str:
    """使用 PBKDF2-HMAC-SHA256 对密码进行加盐哈希。"""
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100000,
    )
    return dk.hex()


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('student', 'dorm_admin', 'counselor')),
    phone TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'frozen')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dormitories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    building TEXT NOT NULL,
    room_no TEXT NOT NULL,
    capacity INTEGER NOT NULL CHECK (capacity > 0),
    occupied INTEGER NOT NULL DEFAULT 0 CHECK (occupied >= 0 AND occupied <= capacity),
    manager_name TEXT NOT NULL DEFAULT '值班宿管',
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'maintenance')),
    UNIQUE (building, room_no)
);

CREATE TABLE IF NOT EXISTS student_profiles (
    user_id INTEGER PRIMARY KEY,
    dorm_id INTEGER NOT NULL,
    college TEXT NOT NULL DEFAULT '网络空间安全学院',
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (dorm_id) REFERENCES dormitories(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS late_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    dorm_id INTEGER NOT NULL,
    record_date TEXT NOT NULL,
    return_time TEXT NOT NULL,
    late_minutes INTEGER NOT NULL CHECK (late_minutes >= 0),
    severity TEXT NOT NULL CHECK (severity IN ('mild', 'severe', 'unreturned')),
    record_type TEXT NOT NULL CHECK (record_type IN ('late_return', 'pre_report', 'unreturned')),
    reason TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('recorded', 'pending', 'approved', 'rejected', 'appealed', 'revoked')),
    operator_id INTEGER NOT NULL,
    review_comment TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE (student_id, record_date),
    FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE RESTRICT,
    FOREIGN KEY (dorm_id) REFERENCES dormitories(id) ON DELETE RESTRICT,
    FOREIGN KEY (operator_id) REFERENCES users(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_late_student_date ON late_records(student_id, record_date);
CREATE INDEX IF NOT EXISTS idx_late_status ON late_records(status);
CREATE INDEX IF NOT EXISTS idx_late_dorm ON late_records(dorm_id);
"""


class DatabaseManager:
    """SQLite 数据库连接与事务管理器。"""

    def __init__(self, db_path: str = DEFAULT_DB_PATH) -> None:
        self.db_path = db_path
        parent = os.path.dirname(os.path.abspath(db_path))
        if parent and not os.path.exists(parent):
            os.makedirs(parent, exist_ok=True)

    @contextmanager
    def get_connection(self) -> Iterator[sqlite3.Connection]:
        """返回开启外键约束并自动管理提交/回滚的数据库连接。"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        """创建全部数据表与索引。"""
        with self.get_connection() as conn:
            conn.executescript(SCHEMA_SQL)

    def seed_demo_data(self) -> None:
        """写入演示账号、宿舍档案及示例晚归/报备记录（幂等）。"""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        today = date.today()
        ym_prefix = today.strftime("%Y-%m")

        with self.get_connection() as conn:
            if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0:
                return

            # 1. 初始化用户：宿管员、辅导员、4 名学生
            users = [
                ("dorm01", hash_password("admin123"), "李宿管", "dorm_admin", "13800001001", "active", now_str),
                ("counselor01", hash_password("admin123"), "甘辅导员", "counselor", "13800001002", "active", now_str),
                ("2024050101", hash_password("123456"), "林明轩", "student", "13900002001", "active", now_str),
                ("2024050102", hash_password("123456"), "陈思琪", "student", "13900002002", "active", now_str),
                ("2024050103", hash_password("123456"), "王浩然", "student", "13900002003", "active", now_str),
                ("2024050104", hash_password("123456"), "周雅婷", "student", "13900002004", "active", now_str),
            ]
            conn.executemany(
                """
                INSERT INTO users (username, password_hash, full_name, role, phone, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                users,
            )

            # 2. 初始化宿舍楼栋与房间
            dorms = [
                ("T1栋", "305", 4, 2, "李宿管", "active"),
                ("T1栋", "412", 4, 1, "李宿管", "active"),
                ("T2栋", "208", 4, 1, "张宿管", "active"),
                ("T3栋", "516", 4, 0, "王宿管", "active"),
            ]
            conn.executemany(
                """
                INSERT INTO dormitories (building, room_no, capacity, occupied, manager_name, status)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                dorms,
            )

            # 3. 绑定学生住宿档案
            profiles = [
                (3, 1, "网络空间安全学院"),
                (4, 3, "网络空间安全学院"),
                (5, 1, "网络空间安全学院"),
                (6, 2, "信息科学技术学院"),
            ]
            conn.executemany(
                "INSERT INTO student_profiles (user_id, dorm_id, college) VALUES (?, ?, ?)",
                profiles,
            )

            # 4. 构造本月示例晚归、报备与预警记录（学生 2024050103 本月累计 3 次触发红色预警）
            d1 = f"{ym_prefix}-03"
            d2 = f"{ym_prefix}-09"
            d3 = f"{ym_prefix}-14"
            d4 = (today - timedelta(days=2)).strftime("%Y-%m-%d")
            d5 = (today - timedelta(days=1)).strftime("%Y-%m-%d")
            d6 = today.strftime("%Y-%m-%d")

            records = [
                # 林明轩（id=3）：1 次已登记轻度晚归 + 1 次待审批提前报备
                (3, 1, d1, "23:18", 18, "mild", "late_return", "实验室调试课程设计项目", "recorded", 1, "", now_str),
                (3, 1, d6, "23:45", 45, "severe", "pre_report", "参加学院学科竞赛集训", "pending", 3, "", now_str),
                # 陈思琪（id=4）：1 次已批准晚归报备（不计违纪）
                (4, 3, d4, "23:35", 35, "severe", "pre_report", "医院就诊返回较晚（附挂号单）", "approved", 2, "情况属实，批准报备", now_str),
                # 王浩然（id=5）：本月 3 次违纪晚归（自动触发红色预警）
                (5, 1, d1, "23:25", 25, "mild", "late_return", "校外聚餐延误返校", "recorded", 1, "", now_str),
                (5, 1, d2, "00:15", 75, "severe", "late_return", "网吧娱乐未按时归寝", "recorded", 1, "", now_str),
                (5, 1, d3, "01:10", 130, "severe", "late_return", "未报备深夜返校", "recorded", 1, "", now_str),
                # 周雅婷（id=6）：1 次申诉中记录
                (6, 2, d5, "23:12", 12, "mild", "late_return", "校园卡消磁门禁补登误差", "appealed", 1, "学生申请核查门禁抓拍时间", now_str),
            ]
            conn.executemany(
                """
                INSERT INTO late_records (
                    student_id, dorm_id, record_date, return_time, late_minutes,
                    severity, record_type, reason, status, operator_id, review_comment, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                records,
            )
