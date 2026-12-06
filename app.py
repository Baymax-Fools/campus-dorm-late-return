"""校园宿舍晚归管理系统 Flask 应用工厂与启动入口。"""

import os
from flask import Flask, jsonify, render_template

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
    def index():
        tpl = os.path.join(app.root_path, "templates", "index.html")
        if os.path.exists(tpl):
            return render_template("index.html")
        return jsonify({"service": "campus-dorm-late-return", "status": "running"})

    return app


if __name__ == "__main__":
    application = create_app()
    print(f"校园宿舍晚归管理系统 API 服务已启动: http://{HOST}:{PORT}")
    application.run(host=HOST, port=PORT, debug=False)
