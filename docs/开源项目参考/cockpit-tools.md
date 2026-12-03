# cockpit-tools

返回 [开源项目参考](索引.md)。本文是外部项目的参考记录，不是本项目的模块文档。

## 基本信息

| 项 | 值 |
| --- | --- |
| 仓库 | `jlcodes99/cockpit-tools` |
| 官网 | 无独立站点，以仓库 README 为准 |
| 文档 | 仓库内 `docs/` 与 README |
| 定位 | 通用 AI IDE 账号管理工具：多账号切换、配额监控、自动唤醒、应用多开 |
| 主语言（仓库统计） | Rust |
| 默认分支 | `main` |
| 最新 Release | `v1.5.6`（2026-12-03） |
| Star / Fork | 20,925 / 1,917 |
| 未关闭 Issue | 67 |
| 分发形态 | macOS dmg、Windows exe/msi/portable zip、Linux deb/rpm/AppImage、`cockpit-cli` 命令行二进制 |

以上数值核实于 2026-12-03，仅为快照。仓库创建于 2026-01-16，近一年增长到两万星。

## 许可证

仓库 API 的 `license` 字段为 `null`，即 GitHub 未识别到许可文件；README 中也没有许可声明段落。

按 GitHub 的说明，无许可文件默认保留全部权利。未逐目录核实是否存在未识别的许可文本，但根目录未见 `LICENSE`。

结论：**不能作为开源代码复用**，包括复制实现、改造后分发。只能参考其功能矩阵与交互形态，技术方案回到依赖自身的文档。

## 技术栈

| 层 | 组成 |
| --- | --- |
| 核心 | Rust；账号凭据的读取、加密回写、配额探测在宿主进程内 |
| 桌面 | Tauri v2；Windows 走 WebView2 |
| 前端 | React + TypeScript + Vite |
| 命令行 | `cockpit-cli`，与桌面端同机同用户的协议版本匹配后可用，输出 JSON |

CLI 只在桌面端运行时可用，说明它不是独立后端，而是宿主进程的客户端——与本项目「前后端分离、后端独立可跑」的形态不同。

## 能力清单

README 有明确的功能分组（1–15 节），以下按原分组归纳。

| 分组 | 能力 |
| --- | --- |
| 仪表盘 | 十六平台账号状态、配额与重置时间、一键刷新与唤醒、进度条 |
| 账号导入（分平台） | OAuth 授权、Token/JSON 导入、本机客户端导入、本机当前登录状态导入；不同平台支持的组合不同 |
| 配额视图 | 按平台展示套餐原始值、用量、重置时间；Grok 查 billing/subscriptions，CodeBuddy CN 查积分包明细 |
| 切号注入 | 按各客户端真实落盘规则写回凭据并启动客户端；修改前展示范围并备份，支持恢复 |
| 应用多开 | 每实例独立用户目录、独立配置与启动参数，可绑定不同账号 |
| 唤醒任务 | 定时提前触发配额重置周期 |
| CLI | `account platforms/list/quota/switch`、`api-service members/add/remove`，`--json` 输出 |
| 其他 | 18 语言、标签与批量操作、配额预警、Codex API 服务（原生 Rust 引擎，多协议兼容） |

平台覆盖包含本项目目标平台：CodeBuddy、CodeBuddy CN、Trae / TraeWork / Trae CN、WorkBuddy AI、Qoder。其中 WorkBuddy AI 明确写「支持浏览器授权、本机或 JSON 导入、积分余额和桌面客户端切号」。

## 与本项目的对照

按本项目当前实现判定：1 项实质重合、1 项部分重合，其余为对方独有。

### 实质重合

| 本项目能力 | 对方对应 | 关键差异 |
| --- | --- | --- |
| 多平台账号登记、启用停用、备注（`accounts` 表） | 账号总览与批量管理 | 对方账号带标签、套餐原始值、优先级与实例绑定；本项目只有平台、标识、状态、备注，没有任何「账号在平台上的真实身份」缓存 |

### 部分重合

| 本项目能力 | 对方对应 | 差异 |
| --- | --- | --- |
| 手工录入凭据 | 四种导入方式 | 本项目输入是一段不透明字符串，无校验、无来源标识；对方按平台分别提供 OAuth / Token-JSON / 本机导入，并在写入前备份原凭据、失败可恢复 |

### 无对应

| 本项目能力 | 说明 |
| --- | --- |
| HTTP 业务接口层（全 POST + 统一响应包） | 对方是桌面应用 + 本地 CLI，不对局域网提供业务 API |

### 对方独有

| 类别 | 能力 |
| --- | --- |
| 账号迁移 | 切号注入：把凭据按客户端落盘规则写回并重启客户端 |
| 隔离 | 多开实例的独立用户目录与参数 |
| 监控 | 配额探测与四态结果（available / stale / failed / unavailable）、配额预警 |
| 自动化 | 唤醒任务提前触发重置周期 |

## 可借鉴方向

借鉴只指功能方向与产品形态。仓库无许可，实现不可复用。

| 方向 | 可行性 | 说明 |
| --- | --- | --- |
| 配额查询结果四态化（有值 / 过期 / 失败 / 平台不支持） | 高 | 本项目尚无额度能力，先定状态语义零成本；直接映射到设计文档的 UNKNOWN / NOT_SUPPORTED 区分 |
| 「导入方式按平台分列」的矩阵式设计 | 中 | 需要平台定义与适配器层；不引入外部组件，但会改变账号创建流程 |
| 平台账号真实身份缓存（套餐、积分、最近同步时间） | 中 | 需要 HTTP 客户端与接口实测，属适配器阶段的工作 |
| 切号注入与多开隔离 | 低 | 前提是操作本机客户端安装，与本项目「本地 Web 管理面板」定位不同，且 WorkBuddy 本地登录态已加密不可读 |

## 信息来源

- 仓库与统计：https://github.com/jlcodes99/cockpit-tools、https://api.github.com/repos/jlcodes99/cockpit-tools（2026-12-03）
- 最新版本与产物：https://api.github.com/repos/jlcodes99/cockpit-tools/releases/latest（2026-12-03）
- 许可证：仓库 API `license: null`；根目录未读到 `LICENSE` 文件
- 能力清单：https://raw.githubusercontent.com/jlcodes99/cockpit-tools/main/README.md（2026-12-03 读取）
- 本项目侧事实：`backend/src/agent_manager/models/account.py`、`services/accounts.py`、`api/accounts.py`、`frontend/src/pages/accounts/AccountsView.vue`
