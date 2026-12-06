# 实验 5：系统详细设计文档

## 1. 核心类结构

- **实体类**：`User`（基类）-> `Student`、`DormAdmin`、`Counselor`（继承关系）；`Dormitory`、`LateRecord`（关联关系）。
- **服务与数据访问类**：`LateRecordService` 聚合 `UserService` 并依赖 `DatabaseManager`，负责跨零点时长计算、严重等级评定、晚归登记、提前报备、7日申诉、审批及月度预警。

## 2. 数据库 3NF 设计（4 张表）

1. `users`：主键 `id`，唯一约束 `username`，检查约束 `role` / `status`。
2. `dormitories`：主键 `id`，联合唯一 `(building, room_no)`，检查约束 `0 <= occupied <= capacity`。
3. `student_profiles`：主键及外键 `user_id -> users(id)`，外键 `dorm_id -> dormitories(id)`，消除楼栋房号的传递依赖。
4. `late_records`：主键 `id`，外键 `student_id`/`dorm_id`/`operator_id`，联合唯一 `(student_id, record_date)`，检查约束 `late_minutes >= 0` 及 6 种状态机取值。

> 完整 UML 类图、时序图、3NF E-R 图、建表 SQL 与业务流程图见 `F:\project\reports\实验5_系统详细设计.docx`。
