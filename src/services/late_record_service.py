"""晚归登记与报备审批模块（LateRecordService）——系统核心业务模块。

实现校园宿舍门禁晚归登记、跨午夜晚归时长精准计算、学生提前报备申请、
宿管/辅导员审批、异常记录申诉复核以及月度违纪晚归自动预警判定。
"""

import re
import sqlite3
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from config import (
    CURFEW_TIME,
    MAX_APPEAL_DAYS,
    MONTHLY_WARNING_THRESHOLD,
    SEVERE_LATE_MINUTES,
)
from src.dao.database import DatabaseManager
from src.models.entities import LateRecord, Student
from src.services.exceptions import (
    BusinessRuleError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from src.services.user_service import UserService

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_YEAR_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class LateRecordService:
    """晚归登记、提前报备、申诉复核与月度预警服务。"""

    def __init__(self, db: DatabaseManager, user_service: UserService) -> None:
        self.db = db
        self.user_service = user_service

    @staticmethod
    def validate_date_str(date_str: str) -> date:
        """校验 YYYY-MM-DD 格式日期并返回 date 对象。"""
        if not date_str or not _DATE_RE.match(date_str):
            raise ValidationError("日期格式错误，应为 YYYY-MM-DD")
        try:
            return datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError as exc:
            raise ValidationError(f"无效日期：{date_str}") from exc

    @staticmethod
    def calculate_late_minutes(
        return_time: str, curfew_time: str = CURFEW_TIME
    ) -> int:
        """计算归寝时间超出门禁宵禁时间的分钟数（支持 00:00~06:00 跨午夜归寝）。

        规则说明：
        - 宵禁时间默认 23:00（1380 分钟）；
        - 当归寝时间落在次日凌晨 00:00~06:00 时，视为跨午夜晚归（+1440 分钟后求差）；
        - 当归寝时间在 06:01~23:00 之间时，视为未晚归，返回 0。
        """
        if not return_time or not _TIME_RE.match(return_time):
            raise ValidationError("归寝时间格式错误，应为 24 小时制 HH:MM（如 23:25 或 00:15）")
        if not curfew_time or not _TIME_RE.match(curfew_time):
            raise ValidationError("宵禁配置时间格式非法")

        curfew_h, curfew_m = map(int, curfew_time.split(":"))
        ret_h, ret_m = map(int, return_time.split(":"))
        curfew_total = curfew_h * 60 + curfew_m
        ret_total = ret_h * 60 + ret_m

        # 凌晨 00:00~06:00 归寝归属前一日晚间跨午夜晚归
        if ret_total <= 6 * 60:
            ret_total += 24 * 60

        diff = ret_total - curfew_total
        return diff if diff > 0 else 0

    @staticmethod
    def classify_severity(late_minutes: int, is_unreturned: bool = False) -> str:
        """根据晚归分钟数或彻夜未归标记评定晚归严重等级。"""
        if is_unreturned:
            return "unreturned"
        if late_minutes > SEVERE_LATE_MINUTES:
            return "severe"
        return "mild"

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> LateRecord:
        """将联表查询行映射为 LateRecord 实体。"""
        return LateRecord(
            id=row["id"],
            student_id=row["student_id"],
            dorm_id=row["dorm_id"],
            record_date=row["record_date"],
            return_time=row["return_time"],
            late_minutes=row["late_minutes"],
            severity=row["severity"],
            record_type=row["record_type"],
            reason=row["reason"],
            status=row["status"],
            operator_id=row["operator_id"],
            review_comment=row["review_comment"] or "",
            created_at=row["created_at"],
            student_username=row["student_username"],
            student_name=row["student_name"],
            building=row["building"],
            room_no=row["room_no"],
            operator_name=row["operator_name"],
        )

    def _fetch_record_joined(
        self, conn: sqlite3.Connection, record_id: int
    ) -> sqlite3.Row:
        """按 ID 联表查询完整晚归记录。"""
        row = conn.execute(
            """
            SELECT lr.*,
                   stu.username AS student_username,
                   stu.full_name AS student_name,
                   d.building, d.room_no,
                   op.full_name AS operator_name
            FROM late_records lr
            JOIN users stu ON lr.student_id = stu.id
            JOIN dormitories d ON lr.dorm_id = d.id
            JOIN users op ON lr.operator_id = op.id
            WHERE lr.id = ?
            """,
            (record_id,),
        ).fetchone()
        if row is None:
            raise NotFoundError(f"晚归记录 ID={record_id} 不存在")
        return row

    def _require_active_student(self, student_id: int) -> Student:
        """校验目标用户为正常在读且已分配宿舍的学生。"""
        user = self.user_service.get_user_by_id(student_id)
        if not isinstance(user, Student):
            raise ValidationError("目标用户不是学生角色")
        if user.status != "active":
            raise BusinessRuleError("该学生账号已冻结，无法办理晚归业务")
        if not user.dorm_id:
            raise BusinessRuleError("该学生尚未分配宿舍房间")
        return user

    def register_late_return(
        self,
        student_id: int,
        record_date: str,
        return_time: str,
        reason: str,
        operator_id: int,
        is_unreturned: bool = False,
    ) -> LateRecord:
        """宿管员/辅导员现场登记学生晚归或彻夜未归记录。"""
        student = self._require_active_student(student_id)
        operator = self.user_service.get_user_by_id(operator_id)
        if not operator.is_manager():
            raise PermissionDeniedError("仅宿管员或辅导员有权登记门禁晚归记录")

        self.validate_date_str(record_date)
        reason = (reason or "").strip()
        if not reason:
            raise ValidationError("请填写晚归原因或现场情况说明")

        if is_unreturned:
            late_minutes = 420  # 彻夜未归按 7 小时（23:00~06:00）记
            norm_time = "06:00"
            rec_type = "unreturned"
        else:
            late_minutes = self.calculate_late_minutes(return_time)
            if late_minutes <= 0:
                raise BusinessRuleError(
                    f"归寝时间 {return_time} 未超过门禁宵禁时间（{CURFEW_TIME}），无需登记晚归"
                )
            norm_time = return_time
            rec_type = "late_return"

        severity = self.classify_severity(late_minutes, is_unreturned=is_unreturned)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        try:
            with self.db.get_connection() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO late_records (
                        student_id, dorm_id, record_date, return_time, late_minutes,
                        severity, record_type, reason, status, operator_id, review_comment, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'recorded', ?, '', ?)
                    """,
                    (
                        student.id,
                        student.dorm_id,
                        record_date,
                        norm_time,
                        late_minutes,
                        severity,
                        rec_type,
                        reason,
                        operator_id,
                        now_str,
                    ),
                )
                row = self._fetch_record_joined(conn, cur.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise BusinessRuleError(
                f"学生 {student.full_name} 在 {record_date} 已存在晚归或报备记录，请勿重复登记"
            ) from exc

        return self._row_to_record(row)

    def submit_pre_report(
        self,
        student_id: int,
        record_date: str,
        expected_return_time: str,
        reason: str,
    ) -> LateRecord:
        """学生提交提前晚归报备申请（等待宿管或辅导员审批）。"""
        student = self._require_active_student(student_id)
        self.validate_date_str(record_date)
        reason = (reason or "").strip()
        if len(reason) < 4:
            raise ValidationError("报备理由至少填写 4 个字符")

        late_minutes = self.calculate_late_minutes(expected_return_time)
        if late_minutes <= 0:
            raise BusinessRuleError(
                f"预计归寝时间 {expected_return_time} 未晚于门禁时间（{CURFEW_TIME}），无需报备"
            )

        severity = self.classify_severity(late_minutes, is_unreturned=False)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        try:
            with self.db.get_connection() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO late_records (
                        student_id, dorm_id, record_date, return_time, late_minutes,
                        severity, record_type, reason, status, operator_id, review_comment, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 'pre_report', ?, 'pending', ?, '', ?)
                    """,
                    (
                        student.id,
                        student.dorm_id,
                        record_date,
                        expected_return_time,
                        late_minutes,
                        severity,
                        reason,
                        student.id,
                        now_str,
                    ),
                )
                row = self._fetch_record_joined(conn, cur.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise BusinessRuleError(
                f"您在 {record_date} 已存在报备或晚归记录，不可重复提交"
            ) from exc

        return self._row_to_record(row)

    def submit_appeal(
        self,
        record_id: int,
        student_id: int,
        appeal_reason: str,
        current_date: Optional[date] = None,
    ) -> LateRecord:
        """学生对已登记的异常晚归记录发起申诉（限记录产生后 7 日内）。"""
        appeal_reason = (appeal_reason or "").strip()
        if len(appeal_reason) < 4:
            raise ValidationError("申诉说明至少填写 4 个字符")

        today = current_date or date.today()
        with self.db.get_connection() as conn:
            row = self._fetch_record_joined(conn, record_id)
            if row["student_id"] != student_id:
                raise PermissionDeniedError("无权申诉他人的晚归记录")
            if row["status"] != "recorded":
                raise BusinessRuleError("仅处于“已登记”状态的晚归记录支持发起申诉")

            rec_day = self.validate_date_str(row["record_date"])
            if (today - rec_day).days > MAX_APPEAL_DAYS:
                raise BusinessRuleError(
                    f"已超过申诉有效期（记录后 {MAX_APPEAL_DAYS} 天内可申诉）"
                )

            conn.execute(
                """
                UPDATE late_records
                SET status = 'appealed', review_comment = ?
                WHERE id = ?
                """,
                (f"【学生申诉】{appeal_reason}", record_id),
            )
            updated = self._fetch_record_joined(conn, record_id)

        return self._row_to_record(updated)

    def review_record(
        self,
        record_id: int,
        decision: str,
        reviewer_id: int,
        comment: str = "",
    ) -> LateRecord:
        """宿管员或辅导员审批学生的提前报备（pending）或晚归申诉（appealed）。"""
        reviewer = self.user_service.get_user_by_id(reviewer_id)
        if not reviewer.is_manager():
            raise PermissionDeniedError("仅宿管员或辅导员有权审批晚归报备与申诉")
        if decision not in ("approve", "reject"):
            raise ValidationError("审批意见 decision 仅支持 approve 或 reject")

        with self.db.get_connection() as conn:
            row = self._fetch_record_joined(conn, record_id)
            cur_status = row["status"]
            if cur_status not in ("pending", "appealed"):
                raise BusinessRuleError(
                    f"当前记录状态为 '{cur_status}'，不支持重复审批"
                )

            if cur_status == "pending":
                next_status = "approved" if decision == "approve" else "rejected"
            else:
                # 申诉通过 -> 撤销违纪记录；申诉驳回 -> 维持原登记
                next_status = "revoked" if decision == "approve" else "recorded"

            final_comment = (comment or "").strip() or (
                "审批通过" if decision == "approve" else "审批驳回"
            )
            conn.execute(
                """
                UPDATE late_records
                SET status = ?, review_comment = ?
                WHERE id = ?
                """,
                (next_status, final_comment, record_id),
            )
            updated = self._fetch_record_joined(conn, record_id)

        return self._row_to_record(updated)

    def get_student_monthly_warning(
        self, student_id: int, year_month: Optional[str] = None
    ) -> Dict[str, Any]:
        """统计学生指定月份的有效违纪晚归次数，并判定是否触发预警。"""
        ym = year_month if year_month is not None else date.today().strftime("%Y-%m")
        if not _YEAR_MONTH_RE.match(ym):
            raise ValidationError("月份格式错误，应为 YYYY-MM（如 2026-11）")
        with self.db.get_connection() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM late_records
                WHERE student_id = ?
                  AND substr(record_date, 1, 7) = ?
                  AND status IN ('recorded', 'rejected', 'appealed')
                """,
                (student_id, ym),
            ).fetchone()
        cnt = int(row["cnt"] or 0)
        if cnt >= MONTHLY_WARNING_THRESHOLD:
            level = "red"
        elif cnt == MONTHLY_WARNING_THRESHOLD - 1:
            level = "yellow"
        else:
            level = "normal"
        return {
            "student_id": student_id,
            "year_month": ym,
            "violation_count": cnt,
            "threshold": MONTHLY_WARNING_THRESHOLD,
            "is_warning": cnt >= MONTHLY_WARNING_THRESHOLD,
            "warning_level": level,
        }

    def list_records(
        self,
        student_id: Optional[int] = None,
        building: str = "",
        status: str = "",
        year_month: str = "",
    ) -> List[LateRecord]:
        """多条件查询晚归与报备记录列表。"""
        sql = """
            SELECT lr.*,
                   stu.username AS student_username,
                   stu.full_name AS student_name,
                   d.building, d.room_no,
                   op.full_name AS operator_name
            FROM late_records lr
            JOIN users stu ON lr.student_id = stu.id
            JOIN dormitories d ON lr.dorm_id = d.id
            JOIN users op ON lr.operator_id = op.id
            WHERE 1 = 1
        """
        params: list = []

        if student_id is not None:
            sql += " AND lr.student_id = ?"
            params.append(student_id)
        if (building or "").strip():
            sql += " AND d.building = ?"
            params.append(building.strip())
        if (status or "").strip():
            sql += " AND lr.status = ?"
            params.append(status.strip())
        if (year_month or "").strip():
            sql += " AND substr(lr.record_date, 1, 7) = ?"
            params.append(year_month.strip())

        sql += " ORDER BY lr.record_date DESC, lr.id DESC"
        with self.db.get_connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_record(r) for r in rows]
