# 实验 4：系统概要设计文档

## 1. 技术选型与总体架构

- **实现技术**：Python 3 + Flask + SQLite 3（轻量级 B/S 架构，无需额外部署独立数据库服务）。
- **总体架构**：经典三层 MVC 架构
  - 表现层（View）：HTML / CSS / JS 前端工作台（学生端、宿管员端、辅导员端）
  - 控制层（Controller）：Flask REST API 蓝图（`/api/*`），负责鉴权、权限拦截与统一响应封装
  - 业务逻辑层（Service）：`UserService`、`DormService`、`LateRecordService`、`StatsService`
  - 数据访问层（DAO）：`DatabaseManager`（SQLite 连接管理、外键开启与事务自动回滚）

## 2. 模块划分与依赖原则

- 控制层单向调用四个业务服务模块。
- 业务层内仅 `LateRecordService` 通过依赖注入单向调用 `UserService` 进行学生住宿档案及操作员角色校验，无循环依赖。
- 四个业务服务统一经由 `DatabaseManager` 访问持久化数据。

> 完整架构图、模块依赖图及 17 项模块间接口定义表见 `F:\project\reports\实验4_系统概要设计.docx`。
