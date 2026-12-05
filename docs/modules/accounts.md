# 账号管理

模块标识：`accounts`。返回 [项目结构](../项目结构文档.md)。

## 职责与入口

负责账号这一实体的完整生命周期：新增、编辑、删除、启用停用，以及登录凭据的加密存储与随账号清理。界面侧提供按平台分组的列表浏览（含平台分段筛选）、抽屉表单录入、行内开关切换与危险删除确认。同时持有平台声明（`adapters/base.py`）：支持哪些平台、各平台具备哪些登录方式与能力。

它不负责：账号有效性检测（`/verify` 未实现，需要平台 adapter）、登录会话（见 [登录会话](auth.md)）、额度查询、签到、账号分组。这些能力一旦落地，凭据读取应通过本模块的 service 而非直接访问模型。

三个写动作（新增、编辑、删除）都会在当前事务内追加一条操作日志，`message` 只记字段名与账号名，不记凭据内容；日志的写入与查询见 [日志与设置](logs-settings.md)。

入口分为协议与界面两侧：

| 侧 | 入口 |
| --- | --- |
| HTTP | `POST /api/v1/accounts/{create,list,get,update,delete}`，注册于 `backend/src/agent_manager/api/accounts.py` |
| 界面 | 侧栏「账号管理」→ `frontend/src/pages/accounts/AccountsView.vue`（按平台分组 + 平台分段筛选）；写入表单在 `frontend/src/components/AccountFormDrawer.vue` |

## 关键实现与协作

### 本模块实现

| 文件 | 职责 |
| --- | --- |
| `backend/src/agent_manager/api/accounts.py` | 五个路由，逐个转调 service，统一用 `success()` 与 `to_read*()` 包装 |
| `backend/src/agent_manager/services/accounts.py` | 业务编排：`save_credential()` 写入或就地覆写凭据，`to_read()` / `to_read_list()` 注入凭据摘要，`create/update/delete` 维护凭据与账号的一致性 |
| `backend/src/agent_manager/services/credentials.py` | 凭据加解密的唯一入口：`encode()` / `decode()` / `summarize()`；非 JSON 的历史数据按 manual 读回 |
| `backend/src/agent_manager/adapters/base.py` | 平台声明：`PLATFORMS`、登录方式、能力集；`get_platform()` 校验，创建账号时拒绝未登记平台 |
| `backend/src/agent_manager/schemas/accounts.py` | `AccountCreate` / `AccountUpdate` 接收 `credential` 明文；`AccountRead` 回传 `credential_id` 与 `credential_summary` |
| `backend/src/agent_manager/schemas/credential.py` | `CredentialPayload`（写入结构）与 `CredentialSummary`（读取摘要） |
| `backend/src/agent_manager/models/account.py` | `accounts` 表：平台、名称、标识、`credential_id`、状态、启用位、备注、时间戳 |
| `backend/src/agent_manager/models/credential.py` | `credentials` 表：仅存 `encrypted_data` 密文与时间戳 |
| `frontend/src/pages/accounts/AccountsView.vue` | 按平台分组的列表（分组头承担平台角标、名称与该平台计数，表格内不设平台列）、平台分段筛选（选中值指向的平台被删空时自动回落「全部」）、空态、凭据来源列、启用开关（乐观更新）、删除确认框、抽屉开关状态与新建预选平台 |
| `frontend/src/components/AccountFormDrawer.vue` | 新增/编辑表单：平台单选、名称、标识、凭据、备注；编辑态展示已有凭据来源与录入时间；新增态接受 `initialPlatform` 预选平台（只接受 `PLATFORM_OPTIONS` 内的值，否则回落到首项） |
| `frontend/src/api/accounts.ts` | 五个接口的薄封装，`account_id` 以查询参数传递 |
| `frontend/src/types/account.ts` | `Account`、`CredentialSummary` 等类型，`PLATFORM_OPTIONS`、`STATUS_META`、`CREDENTIAL_KIND_LABELS` 与判定函数 |

### 跨模块与公共能力

| 来源 | 使用入口 | 协作边界 |
| --- | --- | --- |
| [公共记录 · 响应契约](shared.md#响应契约与异常出口) | `api/response.py` 的 `success()` | 所有成功响应经此包装，异常由全局处理器兜底 |
| [公共记录 · 请求层](shared.md#前端请求层) | `api/request.ts` 的 `post<T>()` | 解包 `data`，非 200 业务码抛 `ApiError` |
| [公共记录 · 密码与密钥](shared.md#配置与密钥) | `core/security.py` 的 `encrypt_credential()` | 只做加解密，不感知账号语义 |
| [公共记录 · 设计令牌](shared.md#设计令牌与原子类) | `styles/tokens.css` 的 `am-tag`、`am-table` 等 | 列表与表单沿用全局取值，不另立配色 |

反向消费者：`frontend/src/pages/dashboard/DashboardView.vue` 直接调用 `listAccounts()` 做统计与平台分组，不经过本模块任何前端封装额外逻辑；它只读，不写账号。

## 关键链路

**创建账号（只选平台）**

```text
AccountFormDrawer 新增态只显示平台
  → POST /accounts/create  {platform}
  → AccountService.create_account()
      ├─ get_platform() 校验平台已登记，未登记直接 400
      ├─ name 为空 → _default_name()：平台-序号，跳号直到不重复（上限 999）
      ├─ account_identifier 为空 → 存空串，语义是「未识别」
      └─ 写 account.create 日志
  → commit → 返回 AccountRead → 前端直接打开登录弹窗
```

**标识由系统写入**

`account_identifier` 没有人工入口：`AccountCreate` 与 `AccountUpdate` 都不接受该字段。写它的只有登录链路——`oauth` 由 `_advance_oauth` 取回身份，`external` 由 `submit_cookie` 的身份识别。`POST /accounts/update` 只覆盖 `name` / `status` / `enabled` / `notes`，名称非空由服务端兜底（传空串直接 400）。

`save_credential()` 只由登录链路调用（`_advance_oauth` 与 `submit_cookie`）：已有 `credential_id` 且记录存在则就地覆写密文，否则新建一条并回填，因此反复登录不会累积记录。

**读取凭据摘要**

`to_read()` 单条、`to_read_list()` 批量（一次 `IN` 查询取出全部密文再映射）。两者都只产出 `CredentialSummary`；解密失败（`InvalidToken` 或结构不合法）时摘要为 `null`，界面按「未录入」展示，不阻断列表。

**删除账号**

先取账号，存在凭据则先 `db.delete(credential)`，再删账号，最后统一 commit。没有数据库级外键级联，清理顺序由 service 保证；绕过 service 直接删 `accounts` 行会留下孤儿密文。

## 凭据结构

密文里存的是 `CredentialPayload` 的 JSON，不再是裸字符串：

| 字段 | 用途 |
| --- | --- |
| `kind` | `oauth` / `token` / `cookie` / `manual`，标识凭据从哪来；当前写入形态为 `oauth`（WorkBuddy）与 `token`（TRAE） |
| `secret` / `cookies` / `oauth` / `local_storage` | 凭据载荷，按来源取用；`has_secret` 由 `secret`、`cookies`、`oauth` 是否有值决定 |
| `platform_uid` / `user_agent` | 平台侧账号标识与浏览器指纹，部分平台的风控与接口校验依赖它们 |
| `captured_at` / `expires_at` | 获取时间与过期时间，驱动界面的过期标记 |

因为是整体 JSON 加密，新增字段不需要改表；`decode()` 遇到非 JSON 内容（升级前的裸字符串）按 `manual` 读回，旧数据无需迁移。

## 状态与关键约束

| 状态／资源 | 权威维护位置 | 生命周期与约束 |
| --- | --- | --- |
| 账号记录 | `services/accounts.py` | 唯一写入方；`id` 由 service 生成 UUID，不由客户端指定 |
| 凭据密文 | `services/accounts.py` 的 `save_credential()` | 与账号同事务；一个账号最多一条，`credential_id` 为空表示尚未录入凭据 |
| 凭据编解码 | `services/credentials.py` | 唯一加解密入口；`core/security.py` 只提供 Fernet，不感知结构 |
| 平台声明 | `adapters/base.py` 的 `PLATFORMS` | 只读定义；创建账号必须命中。界面选项 `PLATFORM_OPTIONS` 仍为前端常量，与 `PLATFORMS` 手工同步；新增平台两处都要登记 |
| 启用开关的界面值 | `AccountsView.vue` 的 `onToggle()` | 先改本地再发请求，失败回滚到切换前的值并提示；请求期间同行开关置 loading 防重复 |
| 表单内容 | `AccountFormDrawer.vue` 的 `form` | 打开时按模式回填，关闭后清空；提交失败不清空 |

实现中的若干约定：

- **账号表单不接收凭据**。`AccountCreate` / `AccountUpdate` 都没有 `credential` 字段，新建成功后界面直接打开登录弹窗；更换凭据只能重新登录。
- **凭据来源只读**。摘要由后端注入，前端不能写 `kind`；唯一写入方是登录会话，按通道产出 `oauth` 或 `token`（未取到令牌时 `cookie`），历史数据里的 `manual` 只读展示，不再产生。
- **标识不可手填**。`account_identifier` 只由登录识别写入，编辑抽屉里是只读展示；`name` 可留空并自动生成，编辑态可改。
- **平台不可改**。`AccountUpdate` 没有 `platform` 字段，前端在编辑态禁用平台单选。要换平台只能删了重建。
- **状态字段由后端默认**。新建账号 `status=ACTIVE`、`enabled=true`，前端不传；`status` 目前没有任何自动流转逻辑，只有手工更新接口能改。
- **删除不可逆**。账号与凭据同时物理删除，没有软删与回收站，因此界面用初始焦点在取消侧的确认框，而不是撤销提示。

## 结构覆盖边界

`/verify` 接口、额度与签到字段、账号分组均不存在于当前实现。设计文档中「账号有效性检测」属 Phase 3，需要平台 adapter 提供真实调用能力，不能由本地校验替代。`adapters/base.py` 已声明各平台的登录方式与能力，登录入口由 [登录会话](auth.md) 消费。
