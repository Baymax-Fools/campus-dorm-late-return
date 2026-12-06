"""校园宿舍晚归管理系统 Flask 应用工厂与启动入口。"""

from flask import Flask, render_template

from config import DEFAULT_DB_PATH, HOST, PORT, SECRET_KEY
from src.controllers import create_api_blueprint
from src.dao import DatabaseManager
from src.services import DormService, LateRecordService, StatsService, UserService


def create_app(db_path: str = DEFAULT_DB_PATH, seed_demo: bool = True) -> Flask:
    """组装 MVC 三层架构并返回 Flask 应用实例。"""
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.secret_key = SECRET_KEY
    app.json.ensure_ascii = False

    db = DatabaseManager(db_path)
    db.init_schema()
    if seed_demo:
        db.seed_demo_data()

    user_service = UserService(db)
    dorm_service = DormService(db)
    late_service = LateRecordService(db, user_service)
    stats_service = StatsService(db)

    app.extensions["services"] = {
        "db": db,
        "user": user_service,
        "dorm": dorm_service,
        "late": late_service,
        "stats": stats_service,
    }

    api_bp = create_api_blueprint(
        user_service=user_service,
        dorm_service=dorm_service,
        late_service=late_service,
        stats_service=stats_service,
    )
    app.register_blueprint(api_bp)

    @app.route("/")
    def index() -> str:
        return render_template("index.html")

    return app


if __name__ == "__main__":
    application = create_app()
    print(f"校园宿舍晚归管理系统已启动: http://{HOST}:{PORT}")
    print("宿管员演示账号: dorm01 / admin123")
    print("辅导员演示账号: counselor01 / admin123")
    print("学生端演示账号: 2024050101 / 123456（或 2024050103 查看红色预警）")
    application.run(host=HOST, port=PORT, debug=False)
