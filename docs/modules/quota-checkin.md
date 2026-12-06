# 额度与签到

返回 [项目结构](../项目结构文档.md)。本页覆盖三个平台的额度查询与签到：WorkBuddy（Phase 3.1）、TRAE（Phase 4）与 Qoder CN。

三个适配器把各自响应归一化成 `adapters/base.py` 里的同一组类型（`QuotaSummary`、`CheckinStatus`、`CheckinResult`、`BillingError`），服务层按平台分派客户端，不按平台名分支。

## WorkBuddy

三条接口，均对 `copilot.tencent.com`，都在 `adapters/workbuddy/billing.py`：

| 用途 | 请求 | 前缀 |
| --- | --- | --- |
| 额度摘要 | `POST /billing/meter/get-user-resource-summary` | **不带** `/v2` |
| 签到状态 | `POST /v2/billing/meter/checkin-activity-status` | 带 `/v2` |
| 签到领取 | `POST /v2/billing/meter/daily-checkin` | 带 `/v2` |

前缀不一致是平台自身的历史遗留。给额度路径加 `/v2` 实测返回 404，`/billing/meter/user-resource-summary` 同样 404。改路径前先单独复测，不要按「统一前缀」的直觉批量替换。

三条请求共用一套头：`Authorization: Bearer <access>`、`X-User-Id`、`X-Domain`、`X-Product: SaaS`、`X-IDE-Type: WorkBuddy`、`X-No-User-Id`、`X-No-Enterprise-Id`。其中两处必须保留：

1. **UA 必须是 `WorkBuddy/<版本>`**。浏览器 UA 与标准库默认 UA 都被判非法来源；`oauth.py` 里用的是 Chrome UA，两者不能互相套用。
2. **`X-User-Id` 取凭据里的 `platform_uid`**，即授权时 `login/account` 返回的 `uid`。缺 uid 直接按 401 报「请重新登录」，不猜。

请求体统一 `{}`。响应外层为 `{code, msg, data}`，`code == 0` 才算成功。

## 额度

### 数据结构

额度摘要返回 `CreditGroups` 四类固定分组：

| Kind | Name | 含义 |
| --- | --- | --- |
| `plan_base` | 套餐基础积分 | 订阅套餐自带 |
| `plan_bonus` | 套餐赠送积分 | 套餐附赠 |
| `addon` | 购买积分 | 单独购买 |
| `benefit` | 平台奖励积分 | 活动所得，签到奖励进这里 |

另有 `TotalCredits` 为四者之和，`SubscriptionPackageName`（实测为「体验版」）与 `IsPaidUser`。

数值在 JSON 里是**字符串**（如 `"766.51000134"`），必须转 float；空串与缺字段留 `None`。

### 落库映射

`QuotaService.refresh()` 一次写入同一 `fetched_at` 的多行，每个分组一行：

- `quota_type` ← `Kind`
- `total` / `remaining` / `used` ← `CycleTotalCapacity` / `CycleRemainCapacity` / `CycleUsedCapacity`
- `unit` ← `CapacityUnit`（实测 `credits`）

`TotalCredits` 不单独落一行：它是分组之和，落库后前端再去求和就会重复计数。

`expires_at` 留空——额度摘要不返回到期时间，不能拿订阅到期日推。

### 读取与合计

`/quotas/list` 只读本地，不触发平台请求。`QuotaService.latest()` 按 `fetched_at` 倒序扫描，每个账号只保留第一批（同一时间戳的整批），历史批次不混入当前展示。

`remaining_total` 由后端计算，且**只在全部分组单位一致时**给出；单位混用时返回 `null`，界面显示「—」。跨单位相加得到的是无意义数字，与「不跨平台求和」是同一条判据。

### 刷新策略

- 页面打开不发平台请求，只有点卡片上的「刷新额度」才调用。
- 不提供一键批量刷新：一次点击对多个账号连续打平台，会触发频率限制，且额度接口没有幂等保证。
- 失败也要写一条 `quota.refresh` 失败日志并提交：额度为空时，日志是区分「没查」与「查了失败」的唯一依据。

### 历史与趋势

`POST /quotas/history` 按账号返回额度快照批次，供报表趋势使用：`days` 为空表示全部时间，批次按 `fetched_at` 升序；同一批刷新的多行归入同一个批次，批次内 `remaining_total` 只在分组单位一致时给出。

历史读取只扫单账号，并限制返回行数；报表侧的「本期消耗」按最早与最新 `used` 的差值估算，最新小于最早时按周期内重置处理。快照只在手动刷新时写入，趋势点密度取决于刷新频率。

## 签到

### 状态不落库

`/checkins/overview` 与 `/checkins/status` 每次都实时查平台。签到状态是「此刻」的事实，落库只会得到过期结论。需要历史看 `checkin_records`。

状态字段除 `active`、`today_checked_in`、`streak_days`、`daily_credit`、`total_credits` 外，还有 `week_progress`（7 个布尔值，本周签到进度）与 `activity_name`、`claim_button_text`、活动起止时间。

批量查询里单个账号失败只写进该条的 `error`，不影响其余账号；界面遇到 `error` 显示「状态未知」而不是「未签到」。把查询失败渲染成未签到，会让用户对签不了的账号反复点击。

### 领取结果与错误码

`POST /v2/billing/meter/daily-checkin` 的业务码按结果处理，不按异常：

| 业务码 | outcome | 落库 status | 语义 |
| --- | --- | --- | --- |
| 0 | `success` | `success` | 本次领取成功，返回 `credit` / `streak_days` |
| 1001 | `already` | `already_checked` | 今日已签，不算失败 |
| 1002 | `ineligible` | `failed` | 不满足条件 |
| 1003 | `inactive` | `failed` | 活动未开放 |
| 10000 | — | `failed` | 瞬时错误，抛 `BillingError` 由调用方处理 |

领取结果不以业务码为唯一依据：`claim_checkin` 先查一次状态（今日已签直接返回 `already`），领取后再复查一次。复查显示今日已签时，即使领取接口返回未知业务码，也按成功/已签处理——平台可能在已签到时返回非 0 码。复查本身失败时退回业务码判定，不把网络问题算成签到失败。

HTTP 401 单独映射为「令牌已失效，请重新登录」，不混进平台业务异常。

`reward_unit` 留 `null`：领取接口只返回数值不声明单位，补一个单位就是猜测。

### 「已验证」与「未实测」的判定

`verified_capabilities` 只由真实调用成功来填。签到这里拆成两件事：

- 状态查询已实测 → 界面照常渲染状态；
- 领取未实测 → 界面仍允许点击，但按钮旁标注「未实测」，`CheckinStatusRead.claim_verified` 为 `false`。

服务层因此**不**用 `verified_capabilities` 拦截 `claim`：领取是唯一能产出验证结果的动作，要求先验证再允许调用会把入口锁死。硬条件仍是平台有适配器、账号启用、凭据可用。当前三个已登记平台都有签到适配器；没有适配器的平台在进入这条路径前就会被拒绝。

状态：WorkBuddy 三项已全部实测（2026-12-04 实测领取 `credit=100`、`streak_days=36`），`verified_capabilities` 含 `login` / `quota` / `checkin`，`claim_verified` 恒为真。该字段保留给后续接入的平台，不要因为当前恒真就删掉。

## TRAE

三条接口，域名分工不同，混用会拿到 404：

| 用途 | 请求 |
| --- | --- |
| 额度 | `GET https://api.trae.com.cn/trae/api/v2/pay/ide_user_ent_usage` |
| 签到状态 | `GET https://api.trae.cn/trae/api/v2/ug/checkin_credits/status` |
| 签到领取 | `POST https://api.trae.cn/trae/api/v2/ug/checkin_credits/claim` |

额度在 `api.trae.com.cn`，签到在 `api.trae.cn`——两个不同站点，鉴权头写法相同，报错不指向域名，路径写错时容易误判。

鉴权优先用会话 Cookie（`Cookie: sid_guard=…; sessionid=…`）。2026-12-04 实测：只带 Cookie、不带 `Authorization` 时，额度、签到状态、签到领取三个接口全部返回 200。令牌 `Authorization: Cloud-IDE-JWT <令牌>` 作为兜底保留。

领取接口额外要求设备头（`X-Uid` / `X-Device-Id` / `X-Machine-Id` / `X-Device-Type`），额度与状态不需要——三个接口的校验强度不同，别按同一个模板套。

### 令牌从哪来

TRAE 没有 WorkBuddy 那样的插件授权接口，也不像 TRAE 早期社区做法那样能读桌面客户端（`iCubeAuthInfo` 是加密二进制）。实测可行的是：登录窗口加载 trae.cn，登录完成后 `localStorage["Cloud-IDE-Token"]` 就是一个 995 字符的 RS256 JWT。

- 主进程 `probeToken()` 扫存储找到 JWT，连同过期时间一起随 `/logins/submit` 提交；
- 后端存 `kind=token` 凭据，**同时保留会话 Cookie**——令牌通常 8 小时过期，Cookie 里有 `sid_guard` / `sessionid` / `X-Cloudide-Session`，是续期的唯一依据；
- 令牌原文只经本机回环传输，日志只记位置、长度、前缀与过期时间。

### 为什么不再需要续期

登录抓到的令牌只有 8 小时（`exp - iat = 28800`），但会话 Cookie 能直接鉴权，所以令牌过期不影响使用：`_request` 先加 Cookie 头，令牌只作兜底。

试过但不可用的方案：`POST /cloudide/api/v3/trae/GenerateTempToken` 能用 Cookie 换到 7 天令牌（`ExpireDuration: 10080` 分钟），但该令牌调 `/trae/api/*` 返回 401——它是 cloudide 侧的临时令牌，不是数据面访问令牌，不能拿来替代。

凭据的 `expires_at` 取 Cookie 与令牌两者较晚的一个。Cookie 的到期时间来自 Electron 的 Cookie 元数据（`expirationDate`），不是从 Cookie 值里解析——字节系的 `sid_guard` 值里读不出时间戳。

不要把令牌写进日志或诊断：诊断文本会进 `operation_logs`，写进去等于把会话凭据存成明文。

### 账号标识

`POST /cloudide/api/v3/trae/GetUserInfo`（`api.trae.com.cn`，只接受 POST，GET 返回 404 空体）返回 `ScreenName`、`NonPlainTextMobile`、`UserID`。标识按可读性取昵称 → 打码手机 → UserID。

注意 `UserID`（16 位，如 2513934666437948）与令牌里的 `data.id`（15 位）不是同一个值，设备头必须用后者。两者混用会让领取被判设备不一致。

登录提交时以平台返回值覆盖 `account_identifier`：该字段是系统专写，历史值来自 Cookie 误抓时期，必然不可信，所以不适用「仅在为空时写入」的规则。

### 额度归一化

`usage_summary.total_amount` → `total`，`consumed_amount` → `used`，`total_balance` → `remaining`，`unit` 固定 `credits`，分组标识 `credit`。三者由平台分别维护，直接照抄，不做交叉校验。

`user_entitlement_pack_list[0].display_desc` 作为套餐名（实测为「免费」），`charge_amount` 非零或套餐名不含「免费」时判为付费。

### 签到归一化

`enable` → `active`，`checked_in || did_checked_in` → 已签，`credits` → 今日可得。平台不返回连续天数与签到累计，字段留空而不是拿额度余额顶替。`week_progress` 为空数组，界面据此隐藏本周进度。

`credits` 不是余额：签到后不会翻倍（实测签到前后都是 100），真实到账体现在额度接口的 `total_balance`（1220.22 → 1320.22）。所以奖励取签到前的 `credits`，用前后差值会得到 0。

### 领取为什么要设备头

领取接口与额度、状态接口的校验强度不同：

| 接口 | 只带 JWT | 备注 |
| --- | --- | --- |
| 额度 | 可用 | — |
| 签到状态 | 可用 | — |
| 签到领取 | **不可用** | 返回业务码 9004「订单参数不正确」 |

领取必须同时满足三条，缺任一条都报 9004：

1. 请求体 `{"req_source": 1}`（国内版；国际版为 2），不能发空对象；
2. 客户端身份头 `X-App-Id` / `x-plugin-channel` / `x-ide-version-code` / `x-ide-token`；
3. 设备头 `X-Uid` / `X-Device-Id` / `X-Machine-Id` / `X-Device-Type`，其中 machine id 为 `sha256("trae-machine:<uid>")`，device id 直接用 uid（19 位数字）。

uid 从令牌 payload 的 `data.id` 取，不依赖凭据里的 `platform_uid`——登录时身份识别可能没命中，但令牌里一定有。

三条件里最容易漏的是 `req_source`：报错文案是「The submitted order parameters are incorrect. Please try placing the order again」，字面像订单参数，实际是请求体为空，不会通过重试恢复。

## Qoder CN

三条接口，均对 `qoder.com.cn`，都在 `adapters/qoder/billing.py`：

| 用途 | 请求 |
| --- | --- |
| 额度与身份 | `GET /api/v2/me/usages/big_model_credits` |
| 签到状态 | `GET /sash/api/v1/me/campaigns?clientType=10&forceRefresh=true` |
| 签到领取 | `POST /sash/api/v1/me/campaigns/{campaignId}/claim` |

鉴权只用网页会话 Cookie；`openapi.qoder.com.cn` 的 Bearer 令牌是另一条路，本项目不采集 PAT。请求头分两类：

- 额度与身份：`Cookie`、`x-requested-with: XMLHttpRequest`、浏览器 UA 与 `Referer`；
- 签到：在 Cookie 基础上必须带 `Cosy-ClientType: 10` 与客户端 UA `Qoder`。实测只带浏览器 UA 时 `campaigns` 恒为空，加上这两个头才会下发每日领取活动；`clientType=10` 查询参数不能替代请求头。

写操作另加 `Origin`、`Content-Type: application/json` 与 `{}` 体；有 `qodercsrftoken` Cookie 时一并带 `X-CSRF-TOKEN`。本次实测账号的 Cookie 中没有 CSRF 键，未带该头也领取成功；代码在存在该 Cookie 时仍会发送，不把它当硬条件。

### 额度归一化

响应按三个资源块分组，每块下的 `quota_detail[]` 才是逐包明细，行字段为 `limit_value` / `used_value` / `remaining_value`：

| 响应块 | 落库 `quota_type` | 展示名 |
| --- | --- | --- |
| `plan_quota` | `qoder_plan` | 套餐额度 |
| `resource_package_quota` | `qoder_addon` | 资源包 |
| `dedicated_resource_package_quota` | `qoder_org` | 组织资源包 |

按资源块求和落一行，unit 固定 `credits`；块缺失或明细全为 0 时不落行，不补 0。现有快照表没有包名与到期时间字段，因此不逐包落库。

同一响应返回 `user_id`：登录提交时尽力写入凭据的 `platform_uid`；页面探测到邮箱或昵称时优先作为账号标识，uid 只作兜底。查询失败不影响凭据保存，原因写入登录日志。

### 签到归一化

`campaigns` 里只认 `actionType == "CLAIM_BENEFIT"` 的行，`VIEW_DETAILS` 等活动不参与判定：

- `active`：存在签到活动；
- `checked_in`：存在签到活动且没有 `CLAIMABLE`；
- `daily_credit` / `today_credit`：签到行 `benefit.amount` 之和；
- `claim_button_text`：有 `CLAIMABLE` 时为「立即领取」。

领取接口幂等：`replayed: true`、HTTP 409 或 `result == "ALREADY_CLAIMED"` 都按「今日已签到」返回，不算失败。国际版需要的设备风控头在 CN 不适用。

### 验证状态

2026-12-05 本机实测通过：

- 额度：返回套餐额度 300、资源包 100，`user_id` 可读；
- 签到状态：`active=true`、`claimable=true`、`daily_credit=100`，活动窗口 10:00–次日 09:59（UTC+8）；
- 领取：`outcome=success`、`credit=100`；领取后资源包由 100 增至 200，签到状态变为 `checked_in=true`。

`verified_capabilities` 因此含 `LOGIN` / `QUOTA` / `CHECKIN`，`claim_verified` 为真。

## 凭据取用

平台调用的凭据统一走 `AccountService.credential_payload(db, account)`，由适配器决定用其中哪些字段：

- 只允许服务层调用；接口层只能拿 `to_read()` 的摘要，不回传明文。
- `oauth` 凭据提供 `access_token` / `domain` / `platform_uid`（WorkBuddy）；`token` 凭据提供访问令牌并同时保留 Cookie（TRAE）；`cookie` 凭据只有会话 Cookie（Qoder CN，`platform_uid` 在登录时由网页额度接口回填）。
- 服务层只要求「`oauth` 或 `cookies` 至少一项非空」；具体用令牌还是 Cookie 由客户端决定，不在这里按平台判断。
- 密文损坏或密钥不匹配时返回 `None`，由调用方转成 400 文案，不抛 500。

## 前端页面

| 页面 | 数据来源 | 关键行为 |
| --- | --- | --- |
| `pages/quotas/QuotasView.vue` | `/accounts/list` + `/quotas/list` | 打开只读本地；只有单卡刷新才打平台；分组进度条按 `used/total` 计算 |
| `pages/checkins/CheckinsView.vue` | `/accounts/list` + `/checkins/overview` + `/checkins/records` | 打开即查平台状态；单账号签到；历史分页；`claim_verified` 为假时标注「未实测」 |
| `pages/dashboard/DashboardView.vue` | `/accounts/list` + `/quotas/list` + `/checkins/overview` | 账号与额度读本地；签到状态与签到页同源实时查询，查询失败显示「状态未知」 |

首页不再由本地签到记录推导今日状态：平台侧已签、本地没有记录时，两处会显示相反。签到状态直接取 `/checkins/overview`，与签到页同一口径；查询失败按「状态未知」展示，不当成未签到。

## 常见误改点

- **给额度路径加 `/v2`**：404。两条前缀不同，别统一。
- **把 UA 换成浏览器 UA**：签到与额度接口直接拒绝，报错文案不指向 UA。
- **漏 `X-User-Id`**：报 401 或业务错误，看起来像令牌失效。
- **把 `TotalCredits` 也落一行**：前端求和翻倍。
- **把签到状态落库**：第二天打开页面看到的是昨天的状态。
- **用 `verified_capabilities` 拦 `claim`**：签到入口永久不可用；正确做法是放行并以 `claim_verified` 标注。
- **平台显示「适配器未实现」时去改前端**：这是服务层按平台分派的正确结果，先检查 `PLATFORMS` 声明与 `QUOTA_CLIENTS` / `CHECKIN_CLIENTS` 是否登记，改界面没有任何作用。
- **额度单位不一致时仍求和**：数字没有意义，必须返回 `null`。
