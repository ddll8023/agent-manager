# 登录会话

模块标识：`auth`。返回 [项目结构](../项目结构文档.md)。

## 职责与入口

把「账号凭据从哪来」产品化：发起一次登录会话，由外部完成采集，后端只接收结果并写入凭据。不负责凭据加解密（见 [账号模块](accounts.md) 的 `services/credentials.py`），也不做有效性验证——`/verify` 仍未实现。

入口：

| 侧 | 入口 |
| --- | --- |
| HTTP | `POST /api/v1/logins/{start,submit,fail,poll,cancel}`，注册于 `backend/src/agent_manager/api/logins.py` |
| 主进程 | `frontend/electron/login-window.ts` 注册 `login:open` / `login:close` / `shell:openExternal` |
| 界面 | 账号列表行「登录」→ `frontend/src/components/LoginDialog.vue` |

## 采集通道

两条通道，后端都不启动浏览器：

| 通道 | 平台 | 机制 |
| --- | --- | --- |
| `oauth` | WorkBuddy | 后端创建插件授权拿登录页地址 → 外壳打开 → 后端轮询换 token 并取账号身份 |
| `external` | TRAE、Qoder CN | 主进程开独立分区窗口登录，轮询该分区 Cookie，命中后回调 `/logins/submit` |

`manual`（手工粘贴凭据）与 `cookie`（用户自行粘贴 Cookie）均已停用：账号表单不接收凭据，登录弹窗也不提供粘贴框。

### 授权通道（WorkBuddy）

授权页必须交给**系统浏览器**打开，不能用应用内窗口：内嵌窗口的 UA 含 `Electron/…`，平台会据此判定为非受信客户端，页面直接渲染「登录失败，请返回客户端重新发起」，而轮询侧看不出任何异常。授权地址还需带 `version` 与 `loginSessionId`，缺这两个参数同样报登录失败。

请求统一带浏览器 UA：标准库默认的 `Python-urllib/3.x` 会被平台拒绝。三个请求都在后端完成：

| 步骤 | 请求 | 说明 |
| --- | --- | --- |
| 1 | `POST /v2/plugin/auth/state?platform=workbuddy` | 带 `X-No-Authorization` 等头，返回 `state` 与 `authUrl`；后端补 `version` + `loginSessionId` |
| 2 | `GET /v2/plugin/auth/token?state=…` | 换取 `accessToken` / `refreshToken` / `expiresIn` / `domain`；用户未完成时业务码 `11217` |
| 3 | `GET /v2/plugin/login/account?state=…` | 带 `Authorization: Bearer`，返回 `nickname` / `phoneNumber` / `uid`；刚签发令牌时会返回 `12151`，需重试 |

`state` 存进 `login_sessions.oauth_state`（模型无此列的老库由启动时 `ensure_columns()` 幂等补列）。轮询推进放在 `LoginService.get()`：`/logins/poll` 每 2 秒触发一次，未完成静默返回。网络异常与平台 5xx 属于瞬时错误，同样静默等待直到会话超时；只有业务错误才落终态。写终态或写凭据前会重新读取库内状态，用户已取消或已超时的会话不会被后到的轮询改回 `success`。

账号标识按 `nickname → phoneNumber → uid` 回填；手机号另外打码存进 `accounts.phone_hint`（如 `153****8976`），昵称是随机串时靠它分辨账号。令牌以 `kind=oauth` 的 `OAuthTokens` 加密落库，额度与签到后续复用同一 access。

TRAE 走窗口通道时存 `kind=token`，结构同样是 `OAuthTokens`，区别只是令牌来自页面存储而非授权交换，且同时保留会话 Cookie。

`/v2/plugin/login/account` 不返回邮箱字段，WorkBuddy 账号体系以手机号为主，因此本项目拿不到邮箱，也不做推测。


### 窗口登录通道（`external`）

外壳在开窗前清空该账号分区的 Cookie 与 localStorage，再开独立分区窗口加载平台登录页，主进程轮询该分区的会话 Cookie；命中后把 Cookie 与身份候选交给 `/logins/submit`。

TRAE 的接口鉴权用 `Authorization: Cloud-IDE-JWT`，这个值不在 Cookie 里，而是页面存储的 `localStorage["Cloud-IDE-Token"]`。因此 TRAE 的完成判定除 Cookie 外还认存储里的 JWT，并把令牌与 Cookie 到期时间一并提交。账号身份也不再依赖页面文本探测：登录后调 `GetUserInfo` 取 `ScreenName` 与打码手机号。

提交字段 `access_token` / `access_token_expires_at` / `cookie_expires_at` 均可选。凭据的 `expires_at` 取令牌与 Cookie 中较晚的一个——TRAE 的令牌只有 8 小时，Cookie 才是长期有效的那个。`cookie_expires_at` 只统计会话类 Cookie（与完成判定同一份名单），并取其中最晚的到期时间：WAF 与埋点 Cookie 的寿命远短于登录态，混入计算会把可用凭据误判成已过期。

#### 身份探测

登录窗口命中会话 Cookie 后、回调 `/logins/submit` 之前，会在窗口内跑一次探测（`frontend/electron/identity-probe.ts`），把可读的邮箱 / 用户名 / uid 一起回传，用于自动回填账号标识。

探测只读页面自身可访问的数据，按可靠性递减：

| 顺序 | 来源 | 命中键 |
| --- | --- | --- |
| 1 | localStorage / sessionStorage 的 JSON 字段 | `email` / `mail` / `username` / `nickname` / `displayName` / `uid` / `sub` |
| 2 | 存储值里的邮箱 | 任意字符串按邮箱正则匹配 |
| 3 | 页面标题与可见文本 | 邮箱正则 |
| 4 | `document.cookie` | 邮箱正则 |
| 5 | 重放页面已请求过的用户信息接口 | `performance.getEntriesByType('resource')` 里匹配 user/account/profile 且非静态资源的 URL，同源 `fetch` 后在响应里找邮箱或 username |

只回传命中的候选，不回传原始存储内容。页面文本与 cookie 放在最后，因为客服邮箱、页脚邮箱都在那里，误命中概率最高。第 5 级只在前面全空时触发，且只重放页面自己发起过的 URL，不猜接口路径。

另外两级由主进程完成，不依赖页面渲染：

| 级别 | 实现 | 说明 |
| --- | --- | --- |
| 最高 | `network-capture.ts` | 用 CDP（`webContents.debugger`）挂 Network 域，收集页面自己发出的 JSON 响应体，从响应里取 email / username / uid |
| 次高 | `identityFromCookies()` | 直接解 Cookie 值里的 JWT payload，取 `email` / `preferred_username` / `sub` |

取候选的实际顺序是 CDP 响应 → Cookie JWT → 页面内探测。抓真实响应优于事后重放：重放常因缺少 header、method 或签名而静默失败。CDP attach 失败（DevTools 占用调试通道）时自动跳过，不影响登录。

未命中时主进程把「JSON 响应的路径与顶层键名 + 页面接口清单」随提交回传，写入 `login.submit` 日志的「诊断：」段——只回传键名不回传值，用于确认平台返回结构。

服务端 `services/identity.py` 做二次校验：优先邮箱（必须通过正则、长度 ≤100、排除 `noreply@` / `support@` 等系统信箱与 `example.com` 类保留域），其次用户名（≤64，含 `@` `/` `:` 的丢弃），最后 uid。**只在该账号标识为空时写入**，用户填过的值不会被平台返回值覆盖。

探测失败不阻断登录：Cookie 照常落库，标识留空，界面显示「未识别」。

## 关键实现与协作

| 文件 | 职责 |
| --- | --- |
| `backend/.../services/logins.py` | 状态机、`oauth` 轮询换 token、Cookie 解析、凭据与标识写入；`fail()` 供外壳回报失败 |
| `backend/.../models/login_session.py` | `login_sessions` 表：平台、账号、方式、状态、失败原因、过期时间、`oauth_state` |
| `backend/.../schemas/logins.py` | `LoginStart` / `LoginCookieSubmit` / `IdentityHints` / `LoginFail` / `LoginRead` |
| `backend/.../api/logins.py` | 五个路由，`session_id` 走查询参数 |
| `frontend/electron/login-window.ts` | 分区窗口与 Cookie 轮询、开窗前清空分区登录态、`oauth` 登录页窗口、`shell:openExternal`、成功/失败回调与超时关闭 |
| `frontend/electron/preload.ts` | 只暴露 `openLogin` / `closeLogin` / `openExternal` |
| `frontend/src/components/LoginDialog.vue` | 按平台声明的 `oauth` / `external` 分支：前者打开系统浏览器授权，后者开窗口登录；轮询会话状态 |
| `frontend/src/types/desktop.d.ts` | `window.desktop` 类型；浏览器态为 undefined |

平台声明来自 `adapters/base.py`：WorkBuddy 为 `oauth`，TRAE 与 Qoder CN 为 `external`。界面通过 `POST /accounts/platforms` 读取，不硬编码；声明为空时弹窗直接提示该平台无可用登录方式，不渲染按钮。

`LoginMode` 为 `oauth` 与 `external`，`/logins/start` 传平台未声明的方式会被 422 拒绝；`LoginRead.mode` 是字符串，用于读回历史记录的 `manual` / `cookie`。

## 状态机

```text
oauth（WorkBuddy）
start → awaiting_user ──后端轮询换到 token──→ success（写凭据 + 回填标识）
                      ├─用户取消──────────────→ expired
                      ├─超过设置的有效期───────→ expired
                      ├─网络异常 / 平台 5xx────→ awaiting_user（继续轮询）
                      └─业务错误──────────────→ failed（network）

external（TRAE / Qoder CN）
start → awaiting_user ──主进程命中会话 Cookie──→ success
                      ├─窗口被关闭──────────────→ failed（network）
                      ├─超过设置的有效期（默认 10 分钟）→ expired
                      └─用户取消 / 弹窗关闭──────→ expired（message=已取消）
```

`pending` 与 `verifying` 在枚举中保留但当前不会出现：没有后台异步采集，也没有有效性探测。

## 状态与关键约束

| 状态／资源 | 权威维护位置 | 生命周期与约束 |
| --- | --- | --- |
| 会话状态 | `services/logins.py` | 终态 `{success, failed, expired}` 不可再改；超时由 `get()` 兜底改写 |
| 登录态分区 | Electron `persist:login-<accountId>` | 每账号一个，落在便携数据目录的 `electron/Partitions/` 下；关闭窗口不清理，但再次发起登录前会清空该分区的 Cookie 与 localStorage，避免旧凭据被当成新登录 |
| 凭据 | 经 `AccountService.save_credential()` | 唯一调用方是本模块：WorkBuddy 存 `oauth`，TRAE 有令牌时存 `token`，取不到令牌时存 `cookie`，Qoder CN 只回传 Cookie、存 `cookie`，并由网页额度接口回填 `platform_uid` |
| 账号标识 | `services/identity.py` 的 `resolve()`；TRAE 另有 `GetUserInfo` 回填，Qoder CN 用网页额度接口的 `user_id` 兜底 | 探测路径只在标识为空时回填；TRAE 的平台返回值会覆盖历史标识（该字段系统专写，历史值来自误抓时期）；Qoder CN 优先用探测到的邮箱/昵称 |
| 平台域名映射 | `login-window.ts` 的 `PLATFORM_DOMAINS` | 决定提交哪些 Cookie；新增平台必须同步 |

实现中的约定：

- **只提交目标域 Cookie**。主进程按 `PLATFORM_DOMAINS` 过滤后再拼接 `Cookie` 头，避免把无关站点的凭据送进后端。
- **会话 Cookie 判定是三重条件**：名称命中 `SESSION_COOKIE_NAMES` 显式名单、不以 `TELEMETRY_PREFIXES` 的开头（`_uet` / `__tea` / `ttwid` / `gfkadpd` 等埋点与设备指纹）、值长度 ≥ 8。此前用 `sid` / `token` 子串匹配，被 `_uetsid`、`__tea_cache_tokens_*` 误命中，登录窗口一打开就回传了一堆埋点值，TRAE 因此得到了无效凭据。平台换名时同步名单，不要再退回通配。
- **窗口关闭要回报失败**。否则会话会停在 `awaiting_user` 直到设置的有效期超时，用户看到的是「一直在等待」。
- **`success` 不等于可用**。没有有效性探测，`message` 固定写「尚未校验」。
- **探测不应阻断登录**。`probeIdentity()` 有 3 秒超时，异常一律按「没取到」处理；它的产出只影响标识可读性。
- **浏览器态不可用**。`window.desktop` 不存在时弹窗只提示，不尝试开窗口；这是开发调试时的正常状态。

## 已知边界

- 登录页若要求扫码、短信或滑块，由用户在窗口内人工完成，程序不代填。
- 分区 Cookie 命中即成功，不做「登录后能否调通接口」的验证；误判的代价是凭据不可用，要等额度/签到接入后才能发现。
- 重新登录会清空该账号分区的 Cookie 与 localStorage，平台侧的「记住我」不会生效，需重新完成一次登录。
- 登录页自身的跳转会以 `ERR_ABORTED` 中断加载，这不代表失败；是否完成由 Cookie/JWT 轮询判定，窗口被关闭时才按失败回报。
- 同一账号已有登录窗口时，再次点击只会聚焦旧窗口，不会新建会话；旧会话超时后需重新发起。
- 便携数据目录不可写时回退系统默认位置，此时登录分区也随之迁移，旧分区中的登录态不会跟随。
