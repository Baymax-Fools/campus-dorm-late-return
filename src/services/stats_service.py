"""统计与预警分析模块（StatsService）。

负责仪表盘关键指标汇总、楼栋晚归分布统计、严重等级分布与高频预警学生排行榜。
"""

import re
from datetime import date
from typing import Any, Dict, List, Optional

from config import MONTHLY_WARNING_THRESHOLD
from src.dao.database import DatabaseManager
from src.services.exceptions import ValidationError

_YEAR_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class StatsService:
    """宿舍晚归数据统计与风险预警分析服务。"""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @staticmethod
    def _resolve_year_month(year_month: Optional[str]) -> str:
        """校验并解析 YYYY-MM 格式查询月份。"""
        ym = year_month if year_month is not None else date.today().strftime("%Y-%m")
        if not _YEAR_MONTH_RE.match(ym):
            raise ValidationError("月份格式错误，应为 YYYY-MM（如 2026-11）")
        return ym

    def get_dashboard_summary(self, year_month: Optional[str] = None) -> Dict[str, Any]:
        """汇总当月晚归总数、待审批报备/申诉数及触发红色预警学生数。"""
        ym = self._resolve_year_month(year_month)
        with self.db.get_connection() as conn:
            counts = conn.execute(
                """
                SELECT COUNT(*) AS total_records,
                       SUM(CASE WHEN substr(record_date, 1, 7) = ? THEN 1 ELSE 0 END) AS month_records,
                       SUM(CASE WHEN status IN ('pending', 'appealed') THEN 1 ELSE 0 END) AS pending_reviews,
                       SUM(CASE WHEN status IN ('recorded', 'rejected', 'appealed')
                                 AND substr(record_date, 1, 7) = ? THEN 1 ELSE 0 END) AS month_violations
                FROM late_records
                """,
                (ym, ym),
            ).fetchone()

            warn_row = conn.execute(
                """
                SELECT COUNT(*) AS warn_cnt FROM (
                    SELECT student_id
                    FROM late_records
                    WHERE substr(record_date, 1, 7) = ?
                      AND status IN ('recorded', 'rejected', 'appealed')
                    GROUP BY student_id
                    HAVING COUNT(*) >= ?
                )
                """,
                (ym, MONTHLY_WARNING_THRESHOLD),
            ).fetchone()

            student_cnt = conn.execute(
                "SELECT COUNT(*) AS cnt FROM users WHERE role = 'student'"
            ).fetchone()["cnt"]

        return {
            "year_month": ym,
            "total_students": int(student_cnt or 0),
            "total_records": int(counts["total_records"] or 0),
            "month_records": int(counts["month_records"] or 0),
            "month_violations": int(counts["month_violations"] or 0),
            "pending_reviews": int(counts["pending_reviews"] or 0),
            "warning_students": int(warn_row["warn_cnt"] or 0),
        }

    def get_building_distribution(self) -> List[Dict[str, Any]]:
        """按楼栋统计违纪晚归次数与总登记次数。"""
        with self.db.get_connection() as conn:
            rows = conn.execute(
                """
                SELECT d.building,
                       COUNT(lr.id) AS total_count,
                       SUM(CASE WHEN lr.status IN ('recorded', 'rejected', 'appealed') THEN 1 ELSE 0 END) AS violation_count,
                       SUM(CASE WHEN lr.severity = 'severe' OR lr.severity = 'unreturned' THEN 1 ELSE 0 END) AS severe_count
                FROM dormitories d
                LEFT JOIN late_records lr ON d.id = lr.dorm_id
                GROUP BY d.building
                ORDER BY violation_count DESC, d.building ASC
                """
            ).fetchall()
        return [
            {
                "building": r["building"],
                "total_count": int(r["total_count"] or 0),
                "violation_count": int(r["violation_count"] or 0),
                "severe_count": int(r["severe_count"] or 0),
            }
            for r in rows
        ]

    def get_warning_ranking(
        self, year_month: Optional[str] = None, limit: int = 10
    ) -> List[Dict[str, Any]]:
        """获取指定月份学生违纪晚归频次排行榜与预警级别。"""
        ym = self._resolve_year_month(year_month)
        with self.db.get_connection() as conn:
            rows = conn.execute(
                """
                SELECT u.id AS student_id, u.username, u.full_name,
                       d.building, d.room_no,
                       COUNT(lr.id) AS violation_count,
                       COALESCE(SUM(lr.late_minutes), 0) AS total_late_minutes
                FROM users u
                JOIN student_profiles sp ON u.id = sp.user_id
                JOIN dormitories d ON sp.dorm_id = d.id
                LEFT JOIN late_records lr
                  ON u.id = lr.student_id
                 AND substr(lr.record_date, 1, 7) = ?
                 AND lr.status IN ('recorded', 'rejected', 'appealed')
                WHERE u.role = 'student'
                GROUP BY u.id
                ORDER BY violation_count DESC, total_late_minutes DESC, u.id ASC
                LIMIT ?
                """,
                (ym, limit),
            ).fetchall()

        result = []
        for r in rows:
            cnt = int(r["violation_count"] or 0)
            level = (
                "red"
                if cnt >= MONTHLY_WARNING_THRESHOLD
                else ("yellow" if cnt == MONTHLY_WARNING_THRESHOLD - 1 else "normal")
            )
            result.append(
                {
                    "student_id": r["student_id"],
                    "username": r["username"],
                    "full_name": r["full_name"],
                    "building": r["building"],
                    "room_no": r["room_no"],
                    "violation_count": cnt,
                    "total_late_minutes": int(r["total_late_minutes"] or 0),
                    "warning_level": level,
                }
            )
        return result
