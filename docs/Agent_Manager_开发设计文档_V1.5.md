# Agent Manager 开发设计文档

V1.5 · 正式版

| 项目属性 | 当前信息 |
| --- | --- |
| 文档版本 | V1.5 |
| 文档状态 | 正式版，与实现同步维护 |
| 创建日期 | 2026-12-03 |
| 最后更新 | 2026-12-04 |
| 产品定位 | 本地运行的多 Agent 平台账号、额度与签到管理工具 |

本文档描述系统当前实现与开发进度。目录与代码职责见 [项目结构文档](项目结构文档.md)，接口字段以 `schemas/` 与代码为准，同一事实不在此重复。

# 1. 项目概述

## 1.1 背景

不同 AI Agent 平台各自维护账号体系、额度体系与签到机制，用户需要在多个平台间反复登录、查询和签到，管理成本高。

## 1.2 目标

1. 统一管理多个平台的账号，凭据加密落库。
2. 查询各账号剩余额度与有效期，按平台独立展示，不跨平台求和。
3. 查看今日签到状态并逐账号手动签到。
4. 提供操作记录与异常日志，全部数据保存在本地。

## 1.3 形态与范围

本地桌面应用：Electron 承载窗口与登录态，后端为 FastAPI + SQLite，界面为 Vue 3。不依赖云端服务，不做多用户与鉴权。

| 平台 | 优先级 | 当前状态 |
| --- | --- | --- |
| WorkBuddy | P0 | 账号与登录已接入；额度查询、签到状态与签到领取均已实测通过 |
| TRAE Agent | P0 | 账号与登录、额度、签到与领取均已实测通过；Cookie 直接鉴权；标识与打码手机号由平台接口回填 |
| Qoder CN | P2 | 账号与登录、额度、签到与领取均已实测通过；Cookie 直接鉴权；uid 由网页额度接口回填 |

# 2. 开发进度

## 2.1 阶段进度

| 阶段 | 范围 | 状态 | 完成度 | 说明 |
| --- | --- | --- | --- | --- |
| Phase 1 基础框架 | Vue 3 + FastAPI 骨架、SQLite、前后端通信 | 已完成 | 100% | 六页路由、统一响应、错误出口、构建与接口实测 |
| Phase 2 账号管理 | 增删改查、启用停用、凭据加密、有效性检测 | 进行中 | 约 85% | 仅账号有效性检测未实现；额度查询成功可作为间接信号，但没有专门的 `/accounts/verify` |
| Phase 2.5 桌面外壳与登录 | Electron 主进程、便携数据目录、登录窗口、登录会话 | 已完成 | 100% | 登录窗口采集链路已落库；未做凭据有效性校验 |
| Phase 3 数据地基 | 额度、签到、日志、设置四张表；适配器验证标记；日志与设置链路 | 已完成 | 100% | 表结构与接口就位 |
| Phase 3.1 WorkBuddy 适配 | 验证、额度、签到 | 已完成 | 100% | 额度、签到状态、签到领取均实测通过；账号有效性检测未单列，留在 Phase 2 |
| Phase 4 TRAE 适配 | 版本确认、认证、额度、签到 | 已完成 | 100% | 额度、签到状态与领取均实测；鉴权用会话 Cookie，令牌过期不影响使用；账号标识由用户信息接口回填 |
| Phase 5 统一管理 | 首页汇总 | 已完成 | 100% | 首页已取本地额度快照与签到记录；批量刷新、批量签到与定时调度经确认不做，范围收敛为手动操作 |
| Phase 6 完善发布 | 异常处理、安全检查、启动与打包 | 部分完成 | 约 60% | 启动脚本、PyInstaller、便携 zip、应用图标已就绪；备份、自动化测试经确认不做 |
| Phase 7 日志与报表 | 日志时间筛选与导出、额度与用量报表 | 已完成 | 100% | 平台概览、账号额度明细、本期消耗与趋势；只读本地快照，不请求平台 |

## 2.2 模块状态

| 模块 | 前端 | 后端 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| 首页总览 | 可用 | 账号与额度读本地，签到状态实时查询 | 可用 | 账号、额度快照在前端聚合，签到状态取 `/checkins/overview` 与签到页同源；查询失败显示「状态未知」 |
| 账号管理 | 可用 | 已实现 | 可用 | 增删改查、启用停用、备注、凭据加密；缺有效性检测 |
| 登录与凭据采集 | 可用 | 已实现 | 可用 | WorkBuddy 走插件授权（同时拿到令牌与身份），TRAE 与 Qoder CN 走窗口登录；Qoder CN 的 uid 由网页额度接口回填；`success` 不代表令牌可用 |
| 额度管理 | 可用 | 已实现 | 可用（WorkBuddy / TRAE / Qoder CN） | 查询平台额度并按分组落快照；Qoder CN 走网页 Cookie 接口，三类资源块均已实测 |
| 签到管理 | 可用 | 已实现 | 可用（WorkBuddy / TRAE / Qoder CN） | 三个平台状态与领取均已实测；仅逐账号手动，无批量与调度 |
| 操作日志 | 可用 | 已实现 | 可用 | 账号、登录、设置、额度刷新、签到五类操作自动写入；支持时间筛选与 CSV 导出 |
| 额度与用量报表 | 可用 | 已实现 | 可用 | 平台/账号额度明细、本期消耗与剩余趋势；签到保留次要摘要 |
| 系统设置 | 可用 | 已实现 | 可用 | 登录会话有效期一项真实生效；运行信息只读展示 |

## 2.3 已验证链路

以下为本机实测通过的链路，可作为回归基线：

1. 开发态启动：`scripts/start-dev.cmd` 拉起 Vite、后端（8307）与 Electron 主窗口；关闭窗口后脚本自行退出，端口释放。
2. 账号接口：`POST /api/v1/accounts/list`、`/accounts/platforms` 返回统一结构，启动时按 Model 建表。
3. 打包态启动：PyInstaller onedir + electron-builder 产物可打开窗口，后端托管随包前端，渲染层正常取数。
4. 构建链：`npm run build`（vue-tsc + vite + tsc）通过；便携 zip 可产出。
5. 日志与设置（Phase 3，服务层脚本实测 15 项断言全通过）：账号增改删与登录发起各写一条日志；`settings` 默认值回落、越界与未登记键返回 400；登录会话有效期取自设置。
6. 建号流程：只传 `platform` 可建号，名称按 `平台-序号` 生成、标识为空；`/accounts/update` 不再接受 `account_identifier`；名称传空串返回 400。
7. 身份识别（external 通道）：`/logins/submit` 带 `identity` 时按 邮箱 → 用户名 → uid 取第一个通过校验的值回填标识，已有标识不覆盖。
8. WorkBuddy 插件授权（实测通过）：`POST /v2/plugin/auth/state?platform=workbuddy` 返回 `state` + 登录页（需补 `version` 与 `loginSessionId`，且必须用系统浏览器打开，内嵌窗口 UA 会被判非受信）；`GET /v2/plugin/auth/token?state=` 换 token（未完成返回业务码 11217）；`GET /v2/plugin/login/account?state=` 取 `nickname` / `phoneNumber` / `uid`。账号标识按 `nickname → phoneNumber → uid` 回填。
9. WorkBuddy 额度（实测通过）：`POST /billing/meter/get-user-resource-summary` 返回 `CreditGroups` 四类分组（`plan_base` / `plan_bonus` / `addon` / `benefit`）与 `TotalCredits`；落库为四行快照，同单位求和与 `TotalCredits` 一致（实测 1266.51）。
10. WorkBuddy 签到状态（实测通过）：`POST /v2/billing/meter/checkin-activity-status` 返回 `active`、`today_checked_in`、`streak_days`、`daily_credit`、`total_credits`、`week_progress` 等活动字段。
11. 签到领取（实测通过）：`POST /v2/billing/meter/daily-checkin` 返回 `credit=100`、`streak_days=36`，落库为 `checkin_records` 一条 `success` 记录；业务码 1001 / 1002 / 1003 分别映射为已签到 / 不满足条件 / 未开放。`verified_capabilities` 已补入 `checkin`。
12. TRAE 令牌获取（实测通过）：登录窗口从 `localStorage["Cloud-IDE-Token"]` 取到 995 字符的 JWT（RS256，8 小时有效），无需实现 OAuth 授权码；同批 Cookie 含 `sid_guard` / `sessionid` / `X-Cloudide-Session` 等真会话凭据，可在令牌过期后重新换。
13. TRAE 额度与签到状态（实测通过）：`GET api.trae.com.cn/trae/api/v2/pay/ide_user_ent_usage` 返回总量 2100、已用 879.78、余额 1220.22；`GET api.trae.cn/trae/api/v2/ug/checkin_credits/status` 返回 `enable=true`、`checked_in=false`、`credits=100`。两者只带 `Authorization: Cloud-IDE-JWT` 即可，不需要机器标识头。
14. TRAE 签到领取（实测通过）：`POST api.trae.cn/trae/api/v2/ug/checkin_credits/claim` 请求体必须是 `{"req_source": 1}`，且要带按 uid 派生的设备头（`X-Uid` / `X-Device-Id` / `X-Machine-Id` 等）；缺任一项返回业务码 9004「订单参数不正确」。领取后额度从 1220.22 增至 1320.22，确认到账 100。

## 2.4 未开始与阻塞

- 批量刷新、批量签到与定时调度不实现：产品定位为手动操作，因此不引入 APScheduler，也不预留相关配置项。
- 账号有效性检测仍无独立接口；额度查询失败只能说明「这次调用不通」，不能区分凭据失效与平台异常。
- TRAE 凭据有效期取 Cookie 到期时间，需在一次登录后才有值；此前的存量凭据按令牌时间显示。
- 代码签名未开始；备份、恢复与自动化测试经确认不做。

# 3. 系统设计

## 3.1 技术栈

| 模块 | 技术 | 状态 |
| --- | --- | --- |
| 界面 | Vue 3 + TypeScript + Vite + Element Plus | 已使用 |
| 桌面外壳 | Electron（主进程 + preload，登录窗口分区） | 已使用 |
| 后端 | Python + FastAPI + SQLAlchemy | 已使用 |
| 数据库 | SQLite，启动时 `create_all` 建表，无迁移链 | 已使用 |
| 凭据加密 | cryptography（Fernet） | 已使用 |
| 平台调用 | 标准库 urllib（`adapters/workbuddy/{oauth,billing}.py`） | 已使用，未引入 HTTPX |
| 调度 | APScheduler | 不引入：无定时任务需求 |
| 后端打包 | PyInstaller onedir | 已使用 |
| 桌面打包 | electron-builder，免安装 zip | 已使用 |

## 3.2 运行时结构

```text
Electron 主进程
  ├─ 固定便携数据目录（开发态 .dev-data/，打包态 <程序目录>/data）
  ├─ spawn 后端并等待就绪（127.0.0.1:8307）
  ├─ 主窗口：打包态加载后端托管的 dist，开发态加载 Vite（:5173）
  └─ 登录窗口：每账号一个 persist 分区，轮询会话 Cookie 后回调后端
FastAPI → SQLAlchemy → SQLite（<data>/agent_manager.db）
```

开发态前端通过 Vite 代理访问 `/api`；打包态前后端同源，不需要放宽 CORS。主窗口关闭即退出整个应用并回收后端，不驻留托盘。

## 3.3 平台接入边界

平台差异集中在 `adapters/base.py` 的静态声明：`login_modes` 与 `capabilities`（login / quota / checkin）。WorkBuddy 为 `oauth`（插件授权），TRAE 与 Qoder CN 为 `external`（窗口登录回传 Cookie）。界面按声明渲染登录入口；未登记的平台在创建账号时直接拒绝。

`manual` 与 `cookie` 两种人工通道均已停用：账号表单不接收凭据，登录弹窗也不再提供 Cookie 粘贴。当前 `LoginMode` 为 `oauth`（WorkBuddy 插件授权）与 `external`（TRAE / Qoder CN 窗口登录），`/logins/start` 传入平台未声明的方式直接 422；`LoginRead.mode` 按字符串返回，用于读回历史记录的 `manual` / `cookie` 取值。

`capabilities` 只表示「平台自身具备什么」，来自产品文档与站点观察；`verified_capabilities` 表示「本机实测通过什么」。当前 WorkBuddy 三项全部实测，TRAE 的 `quota` / `checkin` 已实测，Qoder CN 的 `login` / `quota` / `checkin` 已实测。两者必须分开读：把声明当实现用，界面就会渲染出必然失败的按钮。

额度与签到的实现按平台分在 `adapters/<platform>/billing.py`，与登录链路分开：WorkBuddy 三条接口都在 `copilot.tencent.com`，TRAE 的额度与签到分属两个域名，Qoder CN 走 `qoder.com.cn` 的网页 Cookie 接口。路径前缀、鉴权头与错误码都按平台复测，不按统一模板套。

签到的「状态查询」与「领取」按两个判定处理：已验证时界面正常渲染；未实测时仍允许点击但标注「未实测」，由 `CheckinStatusRead.claim_verified` 下发该状态。理由是若要求先验证再允许调用，领取入口会被自己锁死——领取是唯一能产出验证结果的动作。WorkBuddy、TRAE 与 Qoder CN 均已实测，`claim_verified` 当前恒为真；该字段保留给后续接入的平台。三个已登记平台都已有额度与签到适配器，未登记平台在创建账号时即被拒绝，不进入这条路径。

## 3.4 前端信息架构

七条路由：`/dashboard`、`/accounts`、`/quotas`、`/checkins`、`/logs`、`/reports`、`/settings`，当前全部可用。首页的账号与额度读本地数据，签到状态与签到页同源实时查询；额度页与签到页各自承担平台查询：额度页打开读本地快照、点卡片「刷新额度」才请求平台；签到页打开即实时查询状态；报表页只读本地快照与记录，展示额度明细、本期消耗与趋势。

# 4. 数据模型

当前已建三张表；额度、签到、日志、设置四张表随对应能力加入。

## 4.1 accounts

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | TEXT | 主键，UUID |
| platform | TEXT | 平台标识，取值见 `adapters/base.py` 的 `PLATFORMS` |
| name | TEXT | 自定义名称。未填时由服务端按 `平台-序号` 生成占位名（如 `WorkBuddy-01`），永远非空 |
| account_identifier | TEXT | 昵称、手机号或 uid。只由登录时的身份识别写入（oauth 取 `nickname → phoneNumber → uid`），**不提供人工写入路径**；识别不到留空串，界面显示「未识别」 |
| phone_hint | TEXT | 打码手机号（`153****8976`），oauth 授权独有；只作可辨识补充，不存完整号码 |
| credential_id | TEXT | 凭据引用，可为空 |
| status | TEXT | ACTIVE / DISABLED / EXPIRED / ERROR / UNKNOWN |
| enabled | BOOLEAN | 是否启用 |
| notes | TEXT | 备注 |
| created_at / updated_at | DATETIME | 创建与更新时间 |

账号的建立顺序是「选平台 → 登录」：`name` 可留空并自动生成，`account_identifier` 不接受入参，只由登录身份识别写入。状态当前只能人工修改，没有自动流转；首页「异常账号」按 `EXPIRED` / `ERROR` 统计。

## 4.2 credentials

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | TEXT | 主键 |
| encrypted_data | TEXT | `CredentialPayload` 的 JSON 密文 |
| created_at / updated_at | DATETIME | 时间戳 |

`CredentialPayload` 包含来源（cookie，历史数据可能是 manual）、Cookie 字典、localStorage、平台账号标识与 User-Agent、采集时间、过期时间。读取侧只返回摘要（来源、采集时间、是否已录入），任何接口不回传明文。删除账号时同步删除凭据，不保留孤儿密文。

## 4.3 login_sessions

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | TEXT | 主键 |
| platform / account_id | TEXT | 平台与账号 |
| mode | TEXT | oauth / external；历史记录可能为 manual / cookie |
| oauth_state | TEXT | 插件授权的 state，换 token 时回传；仅 oauth 会话有值 |
| status | TEXT | pending / awaiting_user / verifying / success / failed / expired |
| failure_reason | TEXT | expired / risk_blocked / credential_invalid / network |
| message | TEXT | 结果描述 |
| expires_at | DATETIME | 过期时间，取自设置 `login_session_ttl_minutes`，默认 10 分钟 |
| created_at / updated_at | DATETIME | 时间戳 |

会话只保存过程状态，不保存凭据。终态不可变，超时由读取时兜底改写。`verifying` 保留未用，当前没有有效性探测。

## 4.4 额度、签到、日志、设置

| 表 | 用途 | 关键字段 |
| --- | --- | --- |
| quota_snapshots | 每次刷新保存一条额度快照 | account_id、quota_type、total、remaining、used、unit、expires_at、fetched_at |
| checkin_records | 签到尝试记录，成功与失败都保留 | account_id、status、reward_value/reward_unit、source、message、attempted_at |
| operation_logs | 系统操作与异常 | account_id、operation、status、message、created_at |
| settings | 系统配置键值，值为字符串 | key、value、updated_at |

四条设计约束：

1. 平台未返回的数据允许为空，不推算、不伪造。额度字段为 NULL 表示未知，写 0 会与「确实没有剩余」混淆。
2. 额度快照只追加不覆盖，历史变化只能靠时间序列还原。
3. 操作日志与主操作同事务写入，主操作回滚时日志一并回滚；`message` 不写凭据内容，且截断到 500 字。
4. `settings` 只登记有消费者的配置项，当前仅 `login_session_ttl_minutes`（登录会话有效期，整数 1–1440，默认 10）。未登记的键在保存时直接 400，界面因此不会出现改了也不生效的开关。

写入方与读取方：额度快照由 `QuotaService.refresh` 一次写入同一 `fetched_at` 的多行（平台每个 `CreditGroups` 一行，`quota_type` 存分组标识）；签到记录由 `CheckinService.claim` 每次尝试写一行。签到状态是实时查询结果，刻意不落库——落库只会得到过期结论，需要历史时看 `checkin_records`。`quota_snapshots.expires_at` 当前留空：额度摘要接口不返回到期时间。

# 5. 接口

统一前缀 `/api/v1`，全部 POST，账号与会话标识走查询参数，响应统一为 `{code, message, data}`，HTTP 状态码保持语义值。未登记平台的账号创建直接 400。

## 5.1 已实现

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | /accounts/platforms | 平台清单与能力声明 |
| POST | /accounts/create | 添加账号，只需 `platform`；`name` 留空按规则生成 |
| POST | /accounts/list | 账号列表 |
| POST | /accounts/get | 账号详情 |
| POST | /accounts/update | 修改账号名称、状态、启用与备注；标识不可手工修改 |
| POST | /accounts/delete | 删除账号并清理凭据 |
| POST | /logins/start | 发起登录会话；`mode=oauth` 时创建平台授权并返回 `auth_url` |
| POST | /logins/submit | 主进程回传窗口中的 Cookie 与身份候选，写入凭据并回填账号标识 |
| POST | /logins/fail | 外壳回报失败或超时 |
| POST | /logins/poll | 查询会话状态；oauth 会话在此推进换 token 与写凭据 |
| POST | /logins/cancel | 取消会话 |
| POST | /logs/list | 日志分页查询，筛选条件走请求体，支持起止时间 |
| POST | /logs/export | 按当前筛选导出 CSV，最多 5000 行 |
| POST | /logs/operations | 操作类型选项，供筛选下拉 |
| POST | /logs/detail | 单条日志详情 |
| POST | /reports/quota | 平台概览、账号额度明细、本期消耗与签到摘要；`days=null` 为全部 |
| POST | /settings/list | 配置项与本地运行信息 |
| POST | /settings/save | 按 key 保存配置，返回完整列表 |
| POST | /quotas/list | 按账号返回最新一批额度快照，只读本地；不传 `account_id` 为全部 |
| POST | /quotas/refresh | 真实查询平台额度并写入快照，返回本次分组 |
| POST | /quotas/history | 单账号额度历史批次，供报表趋势使用 |
| POST | /checkins/overview | 全部账号的今日签到状态，单账号失败写在各自 `error` |
| POST | /checkins/status | 单账号签到状态 |
| POST | /checkins/claim | 执行签到并落尝试记录 |
| POST | /checkins/records | 签到历史分页，筛选条件走请求体 |

## 5.2 待实现

| 分组 | 接口 | 依赖 |
| --- | --- | --- |
| 首页 | /dashboard/summary | 可选的聚合接口；当前由前端读账号、额度与签到状态三类接口聚合 |
| 账号 | /accounts/verify | 平台接口与状态流转 |

# 6. 安全

已实现：

- 凭据 Fernet 加密落库；密钥存于 `<data>/.secret_key`（权限 600，首次使用自动生成），可由环境变量 `SECRET_KEY` 覆盖。密钥随 `data/` 一起备份，换机后可解密。
- 凭据明文只出现在登录链路内部：oauth 令牌由后端换取后直接加密落库，`/logins/submit` 只服务 external 通道；账号接口不接收凭据；读取侧仅返回摘要；日志不输出 Token 与 Cookie。
- 仅监听 `127.0.0.1`；开发态 CORS 限定 5173 两个来源。
- 删除账号级联删除凭据。

待完成：登录提交与签到类接口的请求校验、打包侧代码签名。备份与自动化测试经确认不做。

# 7. 打包与分发

开发态：`scripts/start-dev.cmd`（Windows）、`scripts/start-dev.command`（macOS）先起 Vite，再由 Electron 主进程 spawn 后端；启动前清除 `ELECTRON_RUN_AS_NODE`，避免 Electron 以纯 Node 模式运行。

打包态：`scripts/package-mac.command` → `scripts/package-portable.mjs` → electron-builder，只出免安装 zip；后端由 PyInstaller onedir 产出，作为 extraResources 随包；前端 dist 由后端托管。运行数据收进 `<程序目录>/data`，升级替换程序目录不影响数据。

图标资源在 `frontend/build/`（`icon.png`、`icon.ico`、`icon.icns`），electron-builder 默认从此目录取用。

已知限制：Windows 未配置代码签名，首次运行会触发 SmartScreen；macOS 使用 ad-hoc 签名。

# 8. 验收与测试

## 8.1 MVP 验收

| 编号 | 验收项 | 优先级 | 状态 |
| --- | --- | --- | --- |
| 1 | 本地服务正常启动（开发态与打包态） | P0 | 已达成 |
| 2 | 添加多个平台账号 | P0 | 已达成 |
| 3 | 编辑和删除账号 | P0 | 已达成 |
| 4 | 账号凭据安全存储 | P0 | 已达成 |
| 5 | 查询 WorkBuddy 额度 | P0 | 已达成（实测 4 个分组） |
| 6 | 查询 TRAE 额度 | P0 | 已达成（实测余额 1220.22 / 总量 2100） |
| 7 | 查看今日签到状态 | P0 | 已达成（三平台实测） |
| 8 | 支持平台的手动签到 | P0 | 已达成（三平台实测领取） |
| 9 | 额度历史 | P1 | 已达成（报表趋势使用） |
| 10 | 操作日志 | P1 | 已达成 |
| 11 | 数据备份恢复 | P1 | 不做（经确认） |
| 12 | 额度与用量报表 | P1 | 已达成 |

## 8.2 测试现状

仓库无自动化测试，且经确认不做。已完成的手工冒烟覆盖：开发态启动与退出、账号接口读写、打包产物启动、构建链、日志与设置的 15 项服务层断言（临时脚本，未入库）。未覆盖：登录窗口实际登录与 Cookie 提交、会话状态机、凭据有效性、异常与超时路径、日志页、报表页与设置页的界面回归。

# 9. 风险与待确认

1. **平台接口是最大风险**。WorkBuddy 的额度摘要与签到状态已实测通过，但两者都是官方插件通道而非公开 API，第三方复用存在条款与稳定性风险；签到领取已于同日实测通过。TRAE 的额度、签到状态与领取均已实测：额度与状态只带会话 Cookie 或 `Cloud-IDE-JWT` 即可，领取另需设备头与 `req_source`；令牌 8 小时过期是稳定性风险。Qoder CN 走网页同源 Cookie 接口，登录、额度、签到均已实测，但接口未公开、变更风险高于官方插件通道。
2. **TRAE 版本与站点未定**，账号体系与签到入口依赖产品版本确认。
3. **凭据可用性未校验**。登录成功仅代表 Cookie 已保存；失效只能在调用平台接口时暴露，届时需补充 `/accounts/verify` 与状态流转。
4. **无自动化测试**，Phase 3 起接口复杂度上升，回归依赖手工验证。
5. **Windows 未签名**，分发时会有系统提示。

# 10. 变更记录

| 版本 | 日期 | 说明 |
| --- | --- | --- |
| V1.5 | 2026-12-04 | Phase 4 TRAE 适配：确认令牌来源为登录窗口的 `Cloud-IDE-Token`（不走 OAuth 授权码），凭据新增 `kind=token` 并保留会话 Cookie；新增 `adapters/trae/billing.py`（额度、签到状态、签到领取）；额度与签到服务改为按平台分派客户端；`verified_capabilities` 为 TRAE 补入 `quota` 与 `checkin`（领取已实测，扣掉「未实测」标注）；修复凭据过期判定按 UTC 解析 |
| V1.4 | 2026-12-04 | Phase 3.1 WorkBuddy 适配：`adapters/workbuddy/billing.py` 接入额度摘要、签到状态、签到领取三条接口（路径前缀不同，额度不带 `/v2`）；新增 `/quotas/{list,refresh}`、`/checkins/{overview,status,claim,records}` 六个接口与两张前端页面（额度卡片、签到状态与历史）；`verified_capabilities` 补入 `login`、`quota`；签到「状态查询已验证 / 领取未实测」用 `claim_verified` 区分；首页改读本地额度快照与签到记录，不再显示「未接入」；操作日志新增 `quota.refresh`、`checkin.claim` |
| V1.2 | 2026-12-04 | Phase 3 数据地基：新增 quota_snapshots、checkin_records、operation_logs、settings 四表；平台声明拆出 `verified_capabilities`；操作日志与系统设置两条链路打通（含前端页面）；登录会话有效期改为读设置；停用 manual 与 cookie 两种人工凭据通道，账号接口不再接收 `credential`，登录仅保留桌面窗口；建号只需平台，名称与标识改为登录后补填；登录窗口增加页面内身份探测 |
| V1.3 | 2026-12-04 | WorkBuddy 登录改为插件授权（OAuth）：一条通道同时取得令牌与账号身份，标识按 `nickname → phoneNumber → uid` 回填；凭据新增 `kind=oauth` 与 `OAuthTokens`；`login_sessions` 增加 `oauth_state` 并引入启动时幂等补列 |
| V1.1 | 2026-12-04 | 转为正式版：删除初稿的探索性内容与重复章节，聚焦实现与进度；补充 `login_sessions`、`/logins` 接口、桌面外壳、打包与图标、验收与测试现状 |
| V1.0 | 2026-12-03 | 初稿，明确产品方向、功能范围与技术路线 |
