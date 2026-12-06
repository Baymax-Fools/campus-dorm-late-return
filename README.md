# 校园宿舍晚归管理系统（campus-dorm-late-return）

《软件工程实验》课程设计项目仓库。

## 项目简介

本项目以“校园宿舍晚归管理系统”为实践主题，采用 Python 3 与 SQLite 3 实现经典三层 MVC 架构，服务宿舍学生、宿管员和学院辅导员三类角色，覆盖用户认证、宿舍档案、门禁晚归登记、跨零点时长计算、提前报备审批、异常记录 7 日申诉及月度红黄预警等核心业务。

## 当前目录结构（实验 6 阶段）

```text
campus-dorm-late-return/
├── hello.py                          # 实验 1 环境验证脚本
├── config.py                         # 门禁宵禁时间（23:00）与预警阈值等全局配置
├── run_module_demo.py                # 实验 6 核心模块独立运行与接口联动验证脚本
├── docs/                             # 实验 2~5 需求规格与设计文档
└── src/
    ├── models/entities.py            # 领域实体类（User / Student / DormAdmin / Counselor / Dormitory / LateRecord）
    ├── dao/database.py               # SQLite 3NF 建表、约束与事务连接管理器
    └── services/
        ├── exceptions.py             # 分层业务异常定义
        ├── user_service.py           # 用户与权限模块
        ├── dorm_service.py           # 宿舍基础档案模块
        └── late_record_service.py    # 晚归登记、报备审批与预警核心模块
```

## 编码规范约定

- 遵循 Python PEP 8 规范：模块和函数使用小写下划线命名，类使用大驼峰命名，配置常量全大写。
- 公共方法均附带类型注解与中文文档字符串（Docstring），私有辅助方法以单下划线开头。
- 所有 SQL 语句使用 `?` 参数化占位符防止注入，写操作统一通过上下文管理器提交或回滚事务。

## 快速运行核心模块

```cmd
python run_module_demo.py
```

## 当前进度

- [x] 实验 1：开发环境检查、仓库初始化与 Hello World 验证
- [x] 实验 2：需求分析与需求规格说明书编写
- [x] 实验 3：UML 用例建模
- [x] 实验 4：系统概要设计
- [x] 实验 5：系统详细设计
- [x] 实验 6：编码规范与模块化编程（核心模块实现与独立验证）
- [x] 实验 7：版本控制与团队协作（Git Flow 分支演练、合并冲突解决与协作规范）
- [x] 实验 8：单元测试（18 项单元测试、TDD 实践与核心模块 94.3% 语句覆盖率）
- [x] 实验 9：集成测试（6 项 REST API 端到端集成测试与 GitHub Issues 缺陷修复）
- [ ] 实验 10：综合项目整合与课堂演示验收
