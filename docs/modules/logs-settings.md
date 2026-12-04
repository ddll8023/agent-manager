# 日志与设置

模块标识：`logs` / `settings`。返回 [项目结构](../项目结构文档.md)。

本页只记这两条链路的约定：日志在哪写、写到什么程度，配置怎么登记、什么能进界面。

## 操作日志

### 写入时机

日志由后端在业务动作里同步写入，前端不产生日志。`services/operation_logs.py` 的 `OPERATIONS` 是操作类型的唯一登记处，新增记录点必须同步登记，否则日志页会出现无法筛选的孤立取值。

| 操作 key | 触发点 | 状态 |
| --- | --- | --- |
| `account.create` | `AccountService.create_account` | success |
| `account.update` | `AccountService.update_account`，`message` 只记字段名 | success |
| `account.delete` | `AccountService.delete_account`，名称写进 `message` | success |
| `login.start` | `LoginService.start` | success |
| `login.submit` | `LoginService.submit_cookie` | success |
| `login.fail` | `LoginService.fail` 与轮询时发现的超时 | failed |
| `login.cancel` | `LoginService.cancel` | success |
| `setting.update` | `SettingsService.save`，仅在实际有变更时写入 | success |

### 三条硬约束

1. **与主操作同事务**。`record()` 只 `db.add`，不 commit。主操作失败回滚时日志一并回滚，不会留下「操作失败却有成功日志」。
2. **不写凭据内容**。`message` 只放业务描述或平台错误摘要，截断到 500 字。账号标识、备注原文都不入库。
3. **删除账号不删日志**。日志只存 `account_id`，账号删除后该字段失去反查能力，所以删除动作的 `message` 里必须带上账号名。

### 查询

`OperationLogService.query` 用 `outerjoin` 补 `account_name`，返回字典而非 ORM 对象——`account_name` 不属于 `OperationLog` 模型，提前组装可以避免 schema 层再查一次库。分页 `page_size` 夹在 1–100，排序按 `created_at desc, id desc` 保证翻页稳定。

## 系统设置

### 登记式配置

`services/settings.py` 的 `SETTINGS` 是配置项白名单，写库、读库、界面展示全部由它驱动：

- 未登记的键在保存时直接 400，不静默忽略——静默忽略会让调用方以为保存成功；
- 库里值非法（被手工改坏、超出范围）时回落默认值，不让设置问题阻断应用启动；
- 值统一以字符串存库，按 `kind` 转换。目前只有 `int`，范围由 `minimum` / `maximum` 声明。

### 什么配置允许进界面

判据是「有没有读取方」。当前只有一项满足：

| key | 读取方 | 说明 |
| --- | --- | --- |
| `login_session_ttl_minutes` | `LoginService.start` | 登录会话有效期，1–1440，默认 10 分钟 |

调度类配置（自动签到开关、执行时间、刷新间隔）**现在不登记**：APScheduler 未引入，写了也没有消费者，界面上会变成「改了不生效」的假开关。Phase 5 接入调度时按「先有读取方，再登记声明，最后暴露界面」的顺序补。

### 运行信息

`SettingsService.runtime_info` 返回数据库路径与体积、密钥来源（环境变量或密钥文件）与路径、日志条数。这些是只读事实，不做编辑入口。密钥来源的判断依据是 `settings.SECRET_KEY` 是否非空，与 `core/security.py` 的优先级一致。

## 前端页面

| 页面 | 职责 | 关键交互 |
| --- | --- | --- |
| `pages/logs/LogsView.vue` | 日志列表、筛选、分页、全文详情 | 筛选条件先写 `draft`，点「查询」才提交并回到第 1 页；详情二次拉 `/logs/detail`，失败时保留列表行不打断 |
| `pages/settings/SettingsView.vue` | 配置表单与运行信息 | `form` 与 `saved` 双份状态算脏；只提交变化的键，避免无改动也写一条设置日志 |

两页都复用 `am-*` 原子类与 `styles/tokens.css` 的令牌，不引入新配色或 UI 框架。

## 常见误改点

- 在 `record()` 里 commit：会把日志与主操作切成两个事务，主操作之后的失败无法回滚日志。
- 把 `message` 写成平台原始报文：日志列表会变慢，且可能带出凭据相关字段。
- 在 `SETTINGS` 里提前登记调度配置：界面出现假开关，比功能缺失更误导。
- 绕过 `SettingsService` 直接读 `Setting` 表：库里值非法时不会回落默认值，需要每个调用方自己兜底。
