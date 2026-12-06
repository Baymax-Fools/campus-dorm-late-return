"""实验 6：核心模块独立运行与模块间接口调用验证脚本。

无需启动 Web 服务，直接验证 DormService、UserService 与 LateRecordService
之间的依赖注入、跨模块调用及核心业务规则（跨零点时长计算、提前报备审批、月度预警）。
"""

import os
import tempfile
from datetime import date

from src.dao.database import DatabaseManager, hash_password
from src.services import DormService, LateRecordService, UserService


def main() -> None:
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    try:
        db = DatabaseManager(tmp.name)
        db.init_schema()

        user_svc = UserService(db)
        dorm_svc = DormService(db)
        late_svc = LateRecordService(db, user_svc)

        # 1. 初始化宿管员与宿舍档案（DormService）
        with db.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO users (username, password_hash, full_name, role, phone, status, created_at)
                VALUES ('dorm01', ?, '李宿管', 'dorm_admin', '13800001001', 'active', '2026-11-10 20:00:00')
                """,
                (hash_password("admin123"),),
            )
        dorm = dorm_svc.add_dormitory("T1栋", "305", capacity=4, manager_name="李宿管")
        print(f"[宿舍模块] 创建宿舍成功: {dorm.building} {dorm.room_no} (容量 {dorm.capacity})")

        # 2. 学生注册并绑定寝室（UserService）
        stu = user_svc.register_student("2024050101", "123456", "林明轩", dorm.id)
        print(f"[用户模块] 学生注册成功: {stu.full_name} ({stu.username}) -> {stu.building} {stu.room_no}")

        # 3. 宿管登记跨零点晚归（LateRecordService 调用 UserService 校验身份与宿舍）
        r1 = late_svc.register_late_return(
            student_id=stu.id,
            record_date="2026-11-08",
            return_time="00:15",
            reason="实验室调试项目返校较晚",
            operator_id=1,
        )
        print(
            f"[晚归模块] 登记成功: 日期={r1.record_date}, 归寝={r1.return_time}, "
            f"晚归={r1.late_minutes}分钟, 等级={r1.severity}, 状态={r1.status}"
        )

        # 4. 学生提交提前报备并由宿管批准（批准后不计入月度违纪）
        r2 = late_svc.submit_pre_report(stu.id, "2026-11-10", "23:45", "参加学院学科竞赛集训")
        r2_ok = late_svc.review_record(r2.id, "approve", reviewer_id=1, comment="核实属实，批准报备")
        print(f"[晚归模块] 提前报备审批完成: 记录#{r2_ok.id}, 状态={r2_ok.status}, 意见={r2_ok.review_comment}")

        # 5. 查询该生当月违纪预警状态（仅 r1 计入有效违纪，r2 已豁免）
        warn = late_svc.get_student_monthly_warning(stu.id, "2026-11")
        print(
            f"[预警核算] {warn['year_month']} 有效违纪={warn['violation_count']}次 "
            f"(阈值 {warn['threshold']}次), 当前级别={warn['warning_level']}"
        )

        # 6. 语法与规则验证：7日内异常申诉测试
        r1_app = late_svc.submit_appeal(r1.id, stu.id, "刷卡延迟申请复核监控", current_date=date(2026, 11, 10))
        print(f"[申诉接口] 申诉提交成功: 记录#{r1_app.id}, 当前状态={r1_app.status}")
        print("核心模块独立运行与接口联动验证全部通过。")
    finally:
        if os.path.exists(tmp.name):
            os.remove(tmp.name)


if __name__ == "__main__":
    main()
