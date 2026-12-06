"""RESTful API 路由控制器（MVC Controller 层）。"""

from functools import wraps
from typing import Any, Callable, Dict, Tuple

from flask import Blueprint, jsonify, request, session

from src.services.dorm_service import DormService
from src.services.exceptions import (
    AuthenticationError,
    DormSystemError,
    PermissionDeniedError,
    ValidationError,
)
from src.services.late_record_service import LateRecordService
from src.services.stats_service import StatsService
from src.services.user_service import UserService


def _ok(data: Any = None, message: str = "操作成功", status: int = 200) -> Tuple[Any, int]:
    """统一成功 JSON 响应。"""
    return jsonify({"code": 0, "message": message, "data": data}), status


def create_api_blueprint(
    user_service: UserService,
    dorm_service: DormService,
    late_service: LateRecordService,
    stats_service: StatsService,
) -> Blueprint:
    """构建宿舍晚归管理系统 API 蓝图。"""
    bp = Blueprint("api", __name__, url_prefix="/api")

    def require_login(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            if not session.get("user_id"):
                raise AuthenticationError("请先登录系统")
            return func(*args, **kwargs)

        return wrapper

    def require_manager(func: Callable) -> Callable:
        @wraps(func)
        @require_login
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            if session.get("role") not in ("dorm_admin", "counselor"):
                raise PermissionDeniedError("该操作仅限宿管员或辅导员执行")
            return func(*args, **kwargs)

        return wrapper

    @bp.errorhandler(DormSystemError)
    def handle_system_error(err: DormSystemError) -> Tuple[Any, int]:
        return jsonify({"code": err.status_code, "message": err.message, "data": None}), err.status_code

    # -------------------- 1. 用户与认证接口 --------------------
    @bp.route("/auth/register", methods=["POST"])
    def register() -> Tuple[Any, int]:
        payload: Dict[str, Any] = request.get_json(silent=True) or {}
        try:
            dorm_id = int(payload.get("dorm_id", 0))
        except (TypeError, ValueError) as exc:
            raise ValidationError("请选择有效的宿舍房间") from exc

        student = user_service.register_student(
            username=payload.get("username", ""),
            password=payload.get("password", ""),
            full_name=payload.get("full_name", ""),
            dorm_id=dorm_id,
            phone=payload.get("phone", ""),
            college=payload.get("college", "网络空间安全学院"),
        )
        return _ok(student.to_dict(), "学生账号注册成功", 201)

    @bp.route("/auth/login", methods=["POST"])
    def login() -> Tuple[Any, int]:
        payload: Dict[str, Any] = request.get_json(silent=True) or {}
        user = user_service.authenticate(
            username=payload.get("username", ""),
            password=payload.get("password", ""),
        )
        session["user_id"] = user.id
        session["role"] = user.role
        session["username"] = user.username
        return _ok(user.to_dict(), "登录成功")

    @bp.route("/auth/logout", methods=["POST"])
    def logout() -> Tuple[Any, int]:
        session.clear()
        return _ok(None, "已安全退出登录")

    @bp.route("/auth/me", methods=["GET"])
    def me() -> Tuple[Any, int]:
        uid = session.get("user_id")
        if not uid:
            return _ok(None, "未登录")
        return _ok(user_service.get_user_by_id(uid).to_dict(), "已登录")

    @bp.route("/students", methods=["GET"])
    @require_manager
    def list_students() -> Tuple[Any, int]:
        keyword = request.args.get("keyword", "")
        building = request.args.get("building", "")
        students = [s.to_dict() for s in user_service.list_students(keyword, building)]
        return _ok(students)

    # -------------------- 2. 宿舍档案接口 --------------------
    @bp.route("/dorms", methods=["GET"])
    def list_dorms() -> Tuple[Any, int]:
        building = request.args.get("building", "")
        dorms = [d.to_dict() for d in dorm_service.list_dormitories(building)]
        return _ok(dorms)

    @bp.route("/dorms/buildings", methods=["GET"])
    def list_buildings() -> Tuple[Any, int]:
        return _ok(dorm_service.list_buildings())

    @bp.route("/dorms", methods=["POST"])
    @require_manager
    def add_dorm() -> Tuple[Any, int]:
        payload: Dict[str, Any] = request.get_json(silent=True) or {}
        try:
            capacity = int(payload.get("capacity", 4))
        except (TypeError, ValueError) as exc:
            raise ValidationError("床位容量必须为整数") from exc
        dorm = dorm_service.add_dormitory(
            building=payload.get("building", ""),
            room_no=payload.get("room_no", ""),
            capacity=capacity,
            manager_name=payload.get("manager_name", "值班宿管"),
        )
        return _ok(dorm.to_dict(), "宿舍房间创建成功", 201)

    # -------------------- 3. 晚归登记、报备与审批接口 --------------------
    @bp.route("/records", methods=["GET"])
    @require_login
    def list_records() -> Tuple[Any, int]:
        role = session.get("role")
        building = request.args.get("building", "")
        status = request.args.get("status", "")
        year_month = request.args.get("year_month", "")

        if role == "student":
            records = late_service.list_records(
                student_id=session["user_id"],
                status=status,
                year_month=year_month,
            )
        else:
            records = late_service.list_records(
                building=building,
                status=status,
                year_month=year_month,
            )
        return _ok([r.to_dict() for r in records])

    @bp.route("/records/register", methods=["POST"])
    @require_manager
    def register_late() -> Tuple[Any, int]:
        payload: Dict[str, Any] = request.get_json(silent=True) or {}
        student_id = payload.get("student_id")
        if not student_id and payload.get("student_username"):
            stu = user_service.get_student_by_username(payload["student_username"])
            student_id = stu.id
        if not isinstance(student_id, int):
            raise ValidationError("请提供有效的学生 ID 或学号")

        rec = late_service.register_late_return(
            student_id=student_id,
            record_date=payload.get("record_date", ""),
            return_time=payload.get("return_time", ""),
            reason=payload.get("reason", ""),
            operator_id=session["user_id"],
            is_unreturned=bool(payload.get("is_unreturned", False)),
        )
        warning = late_service.get_student_monthly_warning(
            student_id, rec.record_date[:7]
        )
        return _ok({"record": rec.to_dict(), "warning": warning}, "晚归登记成功", 201)

    @bp.route("/records/pre-report", methods=["POST"])
    @require_login
    def submit_pre_report() -> Tuple[Any, int]:
        if session.get("role") != "student":
            raise PermissionDeniedError("仅学生本人可提交提前晚归报备")
        payload: Dict[str, Any] = request.get_json(silent=True) or {}
        rec = late_service.submit_pre_report(
            student_id=session["user_id"],
            record_date=payload.get("record_date", ""),
            expected_return_time=payload.get("return_time", ""),
            reason=payload.get("reason", ""),
        )
        return _ok(rec.to_dict(), "提前报备已提交，请等待宿管或辅导员审批", 201)

    @bp.route("/records/<int:record_id>/appeal", methods=["POST"])
    @require_login
    def appeal_record(record_id: int) -> Tuple[Any, int]:
        if session.get("role") != "student":
            raise PermissionDeniedError("仅学生本人可对晚归记录发起申诉")
        payload: Dict[str, Any] = request.get_json(silent=True) or {}
        rec = late_service.submit_appeal(
            record_id=record_id,
            student_id=session["user_id"],
            appeal_reason=payload.get("appeal_reason", ""),
        )
        return _ok(rec.to_dict(), "申诉已提交，等待宿管/辅导员核查")

    @bp.route("/records/<int:record_id>/review", methods=["POST"])
    @require_manager
    def review_record(record_id: int) -> Tuple[Any, int]:
        payload: Dict[str, Any] = request.get_json(silent=True) or {}
        rec = late_service.review_record(
            record_id=record_id,
            decision=payload.get("decision", ""),
            reviewer_id=session["user_id"],
            comment=payload.get("comment", ""),
        )
        return _ok(rec.to_dict(), "审批处理完成")

    @bp.route("/records/my-warning", methods=["GET"])
    @require_login
    def my_warning() -> Tuple[Any, int]:
        ym = request.args.get("year_month")
        return _ok(late_service.get_student_monthly_warning(session["user_id"], ym))

    # -------------------- 4. 统计与预警接口 --------------------
    @bp.route("/stats/summary", methods=["GET"])
    @require_login
    def stats_summary() -> Tuple[Any, int]:
        ym = request.args.get("year_month")
        return _ok(stats_service.get_dashboard_summary(ym))

    @bp.route("/stats/buildings", methods=["GET"])
    @require_login
    def stats_buildings() -> Tuple[Any, int]:
        return _ok(stats_service.get_building_distribution())

    @bp.route("/stats/warnings", methods=["GET"])
    @require_login
    def stats_warnings() -> Tuple[Any, int]:
        ym = request.args.get("year_month")
        limit = request.args.get("limit", default=10, type=int)
        return _ok(stats_service.get_warning_ranking(ym, max(1, min(limit, 50))))

    return bp
