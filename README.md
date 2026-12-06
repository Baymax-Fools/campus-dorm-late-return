# 校园宿舍晚归管理系统（campus-dorm-late-return）

《软件工程实验》课程设计完整交付仓库（V1.0）。

## 项目简介

本项目以“校园宿舍晚归管理系统”为实践主题，采用 **Python 3 + Flask + SQLite 3** 实现经典三层 MVC 架构，覆盖学生、宿管员和学院辅导员三类角色，完整实现用户注册与认证、宿舍楼栋与床位管理、门禁晚归/彻夜未归登记、跨零点时长与等级计算、学生提前报备与审批、7 日内异常申诉核销、月度违纪红黄预警及楼栋数据统计看板。

## 最终目录结构（V1.0）

```text
campus-dorm-late-return/
├── hello.py                          # 实验 1 环境验证程序
├── config.py                         # 门禁宵禁时间（23:00）与预警阈值等全局配置
├── app.py                            # Flask 应用工厂与 Web 启动入口
├── run_module_demo.py                # 实验 6 核心模块独立运行验证脚本
├── requirements.txt                  # Python 依赖清单（flask）
├── COLLABORATION.md                  # 实验 7 Git 分支与协作规范
├── docs/                             # 实验 2~5 需求规格与设计文档摘要
├── src/
│   ├── models/entities.py            # 领域实体类（User / Student / DormAdmin / Counselor / Dormitory / LateRecord）
│   ├── dao/database.py               # SQLite 3NF 四表建表、约束与事务管理器
│   ├── services/                     # 四大核心业务模块（User / Dorm / LateRecord / Stats）
│   └── controllers/api_routes.py     # REST API 路由控制层（/api/*）
├── templates/index.html              # 响应式 Web 工作台页面
├── static/                           # 前端样式表与交互脚本
└── tests/
    ├── test_unit_late_record.py      # 实验 8：18 项单元测试
    ├── run_unit_coverage.py          # 实验 8：单元测试与覆盖率脚本
    ├── test_integration_api.py       # 实验 9：6 项 REST API 集成测试
    └── run_all_tests.py              # 全量 24 项测试与 5 模块语句覆盖率报告脚本
```

## 快速启动与测试

```cmd
# 1. 启动 Web 系统（默认地址 http://127.0.0.1:5000）
python app.py

# 2. 运行全部 24 项单元测试与 API 集成测试（含语句覆盖率统计）
python tests\run_all_tests.py
```

## 内置演示账号

| 角色 | 账号 | 密码 | 说明 |
| :--- | :--- | :--- | :--- |
| 宿舍管理员 | `dorm01` | `admin123` | 现场登记门禁晚归/未归、审批报备与申诉、维护宿舍档案 |
| 学院辅导员 | `counselor01` | `admin123` | 跨楼栋查看预警名单、审批报备与申诉、查看统计看板 |
| 在校学生 1 | `2024050101` | `123456` | 提交提前报备、查看个人记录、对异常记录发起申诉 |
| 在校学生 2 | `2024050103` | `123456` | 本月已有 3 次有效违纪，登录顶部自动展示红色预警提示 |

## 课程实验完成进度

- [x] 实验 1：开发环境检查、仓库初始化与 Hello World 验证
- [x] 实验 2：需求分析与需求规格说明书编写
- [x] 实验 3：UML 用例建模
- [x] 实验 4：系统概要设计
- [x] 实验 5：系统详细设计
- [x] 实验 6：编码规范与模块化编程
- [x] 实验 7：版本控制与团队协作
- [x] 实验 8：单元测试（18 项用例，核心模块 94.3% 覆盖率）
- [x] 实验 9：集成测试（6 项 API 集成测试与 GitHub Issues 缺陷修复）
- [x] 实验 10：综合项目整合与课堂演示验收（V1.0 发布）
