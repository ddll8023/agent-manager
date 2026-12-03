# 账号管理

模块标识：`accounts`。返回 [项目结构](../项目结构文档.md)。

## 职责与入口

负责账号这一实体的完整生命周期：新增、编辑、删除、启用停用，以及登录凭据的加密存储与随账号清理。界面侧提供列表浏览、抽屉表单录入、行内开关切换与危险删除确认。

它不负责：账号有效性检测（`/verify` 未实现，需要平台 adapter）、额度查询、签到、账号分组。这些能力一旦落地，凭据读取应通过本模块的 service 而非直接访问模型。

入口分为协议与界面两侧：

| 侧 | 入口 |
| --- | --- |
| HTTP | `POST /api/v1/accounts/{create,list,get,update,delete}`，注册于 `backend/src/agent_manager/api/accounts.py` |
| 界面 | 侧栏「账号管理」→ `frontend/src/pages/accounts/AccountsView.vue`；写入表单在 `frontend/src/components/AccountFormDrawer.vue` |

## 关键实现与协作

### 本模块实现

| 文件 | 职责 |
| --- | --- |
| `backend/src/agent_manager/api/accounts.py` | 五个路由，逐个转调 service，统一用 `success()` 包装 |
| `backend/src/agent_manager/services/accounts.py` | 业务编排：`_save_credential()` 加密写入或就地覆写凭据，`create/update/delete` 维护凭据与账号的一致性 |
| `backend/src/agent_manager/schemas/accounts.py` | `AccountCreate` / `AccountUpdate` 接收 `credential` 明文；`AccountRead` 只回传 `credential_id` |
| `backend/src/agent_manager/models/account.py` | `accounts` 表：平台、名称、标识、`credential_id`、状态、启用位、备注、时间戳 |
| `backend/src/agent_manager/models/credential.py` | `credentials` 表：仅存 `encrypted_data` 密文与时间戳 |
| `frontend/src/pages/accounts/AccountsView.vue` | 列表、空态、启用开关（乐观更新）、删除确认框、抽屉开关状态 |
| `frontend/src/components/AccountFormDrawer.vue` | 新增/编辑表单：平台单选、名称、标识、凭据、备注；校验与提交 |
| `frontend/src/api/accounts.ts` | 五个接口的薄封装，`account_id` 以查询参数传递 |
| `frontend/src/types/account.ts` | `Account` 等类型、`PLATFORM_OPTIONS`、`STATUS_META` 与 `getStatusMeta()` |

### 跨模块与公共能力

| 来源 | 使用入口 | 协作边界 |
| --- | --- | --- |
| [公共记录 · 响应契约](shared.md#响应契约与异常出口) | `api/response.py` 的 `success()` | 所有成功响应经此包装，异常由全局处理器兜底 |
| [公共记录 · 请求层](shared.md#前端请求层) | `api/request.ts` 的 `post<T>()` | 解包 `data`，非 200 业务码抛 `ApiError` |
| [公共记录 · 密码与密钥](shared.md#配置与密钥) | `core/security.py` 的 `encrypt_credential()` | 只做加解密，不感知账号语义 |
| [公共记录 · 设计令牌](shared.md#设计令牌与原子类) | `styles/tokens.css` 的 `am-tag`、`am-table` 等 | 列表与表单沿用全局取值，不另立配色 |

反向消费者：`frontend/src/pages/dashboard/DashboardView.vue` 直接调用 `listAccounts()` 做统计与平台分组，不经过本模块任何前端封装额外逻辑；它只读，不写账号。

## 关键链路

**创建带凭据的账号**

```text
AccountFormDrawer 提交
  → POST /accounts/create  {platform, name, account_identifier, notes?, credential?}
  → AccountService.create_account()
      ├─ 先 add(Account)
      └─ 有 credential → _save_credential(): encrypt_credential() → add(Credential) → flush → 回填 credential_id
  → 单事务 commit → 返回 AccountRead（含 credential_id，不含明文）
```

**更新凭据**

`AccountUpdate.credential` 有值时进入 `_save_credential()`：已有 `credential_id` 且记录存在则就地覆写密文，否则新建一条并回填。因此反复改凭据不会累积记录，`credential_id` 保持不变。

**删除账号**

先取账号，存在凭据则先 `db.delete(credential)`，再删账号，最后统一 commit。没有数据库级外键级联，清理顺序由 service 保证；绕过 service 直接删 `accounts` 行会留下孤儿密文。

## 状态与关键约束

| 状态／资源 | 权威维护位置 | 生命周期与约束 |
| --- | --- | --- |
| 账号记录 | `services/accounts.py` | 唯一写入方；`id` 由 service 生成 UUID，不由客户端指定 |
| 凭据密文 | `services/accounts.py` 的 `_save_credential()` | 与账号同事务；一个账号最多一条，`credential_id` 为空表示尚未录入凭据 |
| 启用开关的界面值 | `AccountsView.vue` 的 `onToggle()` | 先改本地再发请求，失败回滚到切换前的值并提示；请求期间同行开关置 loading 防重复 |
| 表单内容 | `AccountFormDrawer.vue` 的 `form` | 打开时按模式回填，关闭后清空；提交失败不清空 |

实现中的若干约定：

- **凭据可为空**。允许先建账号后补凭据，读取侧永远不回显明文，编辑时输入框留空表示不修改。
- **平台不可改**。`AccountUpdate` 没有 `platform` 字段，前端在编辑态禁用平台单选。要换平台只能删了重建。
- **状态字段由后端默认**。新建账号 `status=ACTIVE`、`enabled=true`，前端不传；`status` 目前没有任何自动流转逻辑，只有手工更新接口能改。
- **删除不可逆**。账号与凭据同时物理删除，没有软删与回收站，因此界面用初始焦点在取消侧的确认框，而不是撤销提示。

## 结构覆盖边界

`/verify` 接口、额度与签到字段、账号分组均不存在于当前实现。设计文档中「账号有效性检测」属 Phase 3，需要平台 adapter 提供真实调用能力，不能由本地校验替代。
