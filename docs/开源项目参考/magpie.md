# magpie

返回 [开源项目参考](索引.md)。本文是外部项目的参考记录，不是本项目的模块文档。

## 基本信息

| 项 | 值 |
| --- | --- |
| 仓库 | `yetone/magpie` |
| 官网 | https://usemagpie.ai |
| 文档 | 以仓库 README 为准，独立文档站未核实 |
| 定位 | 把用户已付费的多个 AI 计划与 API key 聚合成一个池，经本地网关供任意 agent 使用；某个计划额度用尽时切到下一个 |
| 主语言（仓库统计） | Go |
| 默认分支 | `main` |
| 最新 Release | `v0.1.5491`（2026-12-03） |
| Star / Fork | 45,209 / 4,165 |
| 未关闭 Issue | 5,954 |
| 分发形态 | macOS dmg/zip、Windows exe、Linux 二进制、CLI、Docker 镜像、TUI / web UI / 菜单栏应用 |

以上数值核实于 2026-12-03，仅为快照。版本号停在 `0.1.x` 而构建号已到 5491，说明按提交连续发版而非语义化版本。

## 许可证

根目录 `LICENSE` 为 MIT，版权方 `Copyright (c) 2026 yetone`，为标准 MIT 全文，未读到例外目录声明。

仓库 API 的 `license.spdx_id` 为 `MIT`，与实际文件一致。子目录是否存在独立许可未逐一核实。

结论：代码可用于商用与衍生，保留版权与许可声明即可。这是三个对标项目中唯一可安全参考实现的。

## 技术栈

| 层 | 组成 |
| --- | --- |
| 核心 | Go 单体；本地网关承担协议翻译（OpenAI Chat / Responses、Anthropic Messages、Gemini） |
| 插件 | 插件跑在 Bun 上，首次使用时下载；middleware 为 JavaScript，可改写请求、读流式事件 |
| 桌面 | GTK / WebKitGTK 外壳（Linux）、macOS app bundle；另有 `-tags nogui` 的纯终端构建用于容器 |

插件与网关的分工值得注意：协议适配与路由在 Go 内核，平台差异靠插件补，避免内核跟着平台改。

## 能力清单

README 未提供「全部功能」独立页，以下按 README 自身分组归纳。

| 分组 | 能力 |
| --- | --- |
| Providers | preset、订阅、coding plan、按量 key、本地模型、插件；模型以 `provider/model` 命名 |
| 凭据来源 | 手工粘贴 key、订阅登录、读取本机 agent 已登录的 sign-ins（Claude Code / Codex 的文件与 Keychain）、从其他工具导入、插件登录 |
| Routing groups | `smart`、`order`、`rotate`、`usage`、`pace` 五种策略，支持嵌套组与意图路由 |
| 网关 | `127.0.0.1:3425`，对外提供 OpenAI / Anthropic / Gemini 兼容入口，含 streaming、tool calls、reasoning 翻译 |
| 用量与额度 | 按 key / plan / account 展示 balances 与 quota windows，窗口将重置且余额未用时提醒 |
| 自动化 | Daily warm-up：按设定时间或上一个窗口重置时，提前启动 Claude / ChatGPT 账号的 5 小时窗口 |
| Agent 接管 | 重写各 agent 的配置文件指向网关，保留注释与格式；profiles 可切换多套配置 |
| 隐私 | 本地把 key、密码、邮箱替换为占位符再发出，回复时还原；默认关闭 |
| 共享与同步 | 局域网共享（带命名 gateway key 与额度上限）、Remote magpie、Docker；备份走文件 / WebDAV / S3 / 加密 GitHub 仓库 |

**关于签到**：官方 README 未声明 check-in 能力，只有 Daily warm-up。社区插件（见下）自带签到，与本体的能力要分开看。

## WorkBuddy 订阅登录（2026-12-04 实测）

WorkBuddy 不在 magpie 本体里，由社区插件 `magpie-workbuddy`（`MYCF711/magpie-workbuddy`，npm 同名包，实测版本 0.1.4）提供，插件声明两个 provider：`workbuddy`（国服，`copilot.tencent.com/v2`）与 `workbuddy-ai`（国际版）。插件 README 声明国服支持签到与限时补偿，国际版不支持。

插件源码 `src/workbuddy/runtime.mjs` 里的授权链路共三个请求，本项目已按此实测通过：

| 步骤 | 请求 | 关键点 |
| --- | --- | --- |
| 1 | `POST /v2/plugin/auth/state?platform=workbuddy` | 需带 `X-No-Authorization` / `X-No-User-Id` / `X-No-Enterprise-Id` / `X-No-Department-Info`，返回 `state` 与登录页地址 |
| 2 | `GET /v2/plugin/auth/token?state=…` | 返回 `accessToken` / `refreshToken` / `expiresIn` / `domain`；用户未完成时业务码 `11217`，需继续轮询 |
| 3 | `GET /v2/plugin/login/account?state=…` | 带 `Authorization: Bearer` 与 `X-Domain`，返回 `uid` / `nickname` / `phoneNumber` / `avatarUrl` / `oneidAccountId` 等；令牌刚签发时可能返回 `12151`，需重试 |

两条与「能不能接上」直接相关的经验：

1. 登录页必须用**系统浏览器**打开，应用内窗口的 UA 含 `Electron/…` 会被平台判为非受信客户端，页面直接显示「登录失败」。授权地址还需补 `version` 与 `loginSessionId`，缺了同样失败。
2. 请求要带常规浏览器 UA，标准库默认的 `Python-urllib/3.x` 会被拒。

该接口集属于官方插件通道，不是公开 API，第三方复用存在条款与稳定性风险。

## 与本项目的对照

按本项目当前实现（账号 CRUD、凭据加密落库、无适配器层、额度与签到未实现）判定：1 项实质重合、2 项部分重合，其余为对方独有。

### 实质重合

| 本项目能力 | 对方对应 | 关键差异 |
| --- | --- | --- |
| 多平台账号集中登记（`accounts` 表：平台、名称、标识、状态、启用位、备注） | Providers / accounts 列表 | 对方以 provider 为一级概念、账号挂在 provider 下；本项目平台是账号上的一个字符串字段，没有平台级实体 |

### 部分重合

| 本项目能力 | 对方对应 | 差异 |
| --- | --- | --- |
| 凭据加密存储（Fernet 单密钥，`credentials.encrypted_data`） | 凭据保存与读取 | 本项目明文只在入参出现、读侧只回传 `credential_id`；对方同时从 Keychain 与客户端文件读取凭据，服务端加密实现未核实，无法比较强度 |
| 手工录入凭据（一个自由字符串） | 多来源凭据接入 | 输入物不同：本项目是人填一段不透明文本，对方是「发现已有登录 + 订阅登录 + 手工 key」三条链路；本项目没有「登录」这个动作，也就没有过期、刷新与失效检测 |

### 无对应

| 本项目能力 | 说明 |
| --- | --- |
| 统一响应契约与异常出口 | 对方是本地网关 + 多形态 UI，没有等价 HTTP 业务接口层，无法对照 |

### 对方独有

| 类别 | 能力 |
| --- | --- |
| 接入 | 订阅登录、本机 agent 登录态发现、插件登录 |
| 网关 | 多协议翻译、本地端口统一接入、局域网共享 |
| 调度 | routing groups 五种策略、额度窗口归一、Daily warm-up |
| 工程化 | 隐私占位符过滤、配置重写保留原格式、多端备份 |

## 可借鉴方向

借鉴只指功能方向与产品形态。对方为 MIT，实现可参考，但仍以依赖自身文档为准。

| 方向 | 可行性 | 说明 |
| --- | --- | --- |
| 凭据来源分层：手工 / 登录 / 导入三路并存，而不是只留一条 | 高 | 纯结构改动，本项目 `AccountCreate.credential` 已是可选，扩成带来源标识的结构即可，无新依赖 |
| 平台作为一级实体，账号挂在平台下 | 高 | 现在 `platform` 是账号字段，平台能力（是否支持签到、登录方式）无处安放；抽出平台定义后适配器才有归属 |
| 额度窗口按平台归一后展示 | 中 | 需要 HTTP 客户端（本项目当前无 httpx）与各平台接口实测；归一模型本身不依赖新组件 |
| 本机 agent 登录态发现 | 低 | 对本项目目标平台不成立：WorkBuddy 桌面端登录态为 AES-GCM 信封、密钥不落盘，2026-12-03 实测不可读 |

## 信息来源

- 仓库与统计：https://github.com/yetone/magpie、https://api.github.com/repos/yetone/magpie（2026-12-03）
- 最新版本：https://api.github.com/repos/yetone/magpie/releases/latest（2026-12-03）
- 许可证：https://raw.githubusercontent.com/yetone/magpie/main/LICENSE
- 能力清单：https://github.com/yetone/magpie 的 README（2026-12-03 读取）
- 本项目侧事实：`backend/src/agent_manager/models/account.py`、`models/credential.py`、`services/accounts.py`、`core/security.py`、`schemas/accounts.py`、`backend/pyproject.toml`、`docs/modules/accounts.md`
- WorkBuddy 本地凭据不可读：2026-12-03 本项目 Phase 3 可行性核查实测记录
