# Trae Account Manager

返回 [开源项目参考](索引.md)。本文是外部项目的参考记录，不是本项目的模块文档。

## 基本信息

| 项 | 值 |
| --- | --- |
| 仓库 | `Yang-505/Trae-Account-Manager` |
| 官网 | 无独立站点，以仓库 README 为准 |
| 文档 | 仓库 README |
| 定位 | Trae IDE 的多账号管理工具：Token 导入、一键切号、用量监控、机器码管理 |
| 主语言（仓库统计） | TypeScript |
| 默认分支 | `main` |
| Star / Fork | 218 / 47 |
| 仓库创建 / 最后推送 | 2026-01-15 / 2026-02-09 |
| 分发形态 | Windows 安装包（README 给出 Tauri 构建命令） |

以上数值核实于 2026-12-04，仅为快照。最新 Release 未核实。存在两个二次开源分支（如 `Samshld03/Trae-Account-Manager`），star 均为个位数，不作为独立对象记录。

## 许可证

根目录文件列表中没有 `LICENSE`，GitHub API 的 `license` 字段为 `null`，README 未声明许可，只有免责声明（「仅供学习和技术研究使用」「严禁商业用途」「不得用于绕过软件正当授权机制」）。

结论：**无许可即保留全部权利，不能复用代码**。只能参考功能形态与交互设计。

## 技术栈

| 层 | 组成 |
| --- | --- |
| 桌面 | Tauri（README 的 `npm run tauri dev/build`） |
| 前端 | TypeScript + Vite，`src/` 与 `src-tauri/` 分列 |

## 能力清单

按 README 的功能分组归纳，不改变原文分类。

| 分组 | 能力 |
| --- | --- |
| 添加账号 | 输入 Trae Token 添加；添加后**自动获取账号信息（邮箱、用户名、头像）**并绑定机器码 |
| 账号切换 | 关闭 Trae IDE → 清除旧登录状态 → 写入新账号信息 → 重新打开；切换前二次确认 |
| 账号信息 | 展示邮箱、用户名、状态（正常/异常）、类型（礼包/普通）、添加时间 |
| 用量监控 | 今日用量、总量、剩余额度与进度条；使用记录按时间筛选，含 Token 数与模型 |
| 机器码管理 | 查看/复制/刷新 IDE 机器码、清除登录状态、重置机器码；每个账号绑定独立机器码 |
| 设置与数据 | 自动扫描或手动指定 Trae.exe 路径；账号数据导出/导入 JSON；清空数据 |

Token 的来源在 README 中写明：从 Trae IDE 开发者工具的 Local Storage（`iCubeAuthInfo`）复制 `token` 字段。

## 与本项目的对照

按本项目当前实现（`accounts` 表 + `oauth`/`external` 两条登录通道 + 额度签到仅有表）判定。

| 本项目能力 | 对方对应 | 关键差异 |
| --- | --- | --- |
| 平台账号登记（`accounts`） | 账号列表 | 对方把平台返回的**真实身份**（邮箱、用户名、头像）缓存在本地并在列表展示；本项目的 `account_identifier` 只存一个标识串、`phone_hint` 只存打码手机号，没有头像与静态资料 |
| TRAE 登录（`external`，窗口抓 Cookie） | Token 导入 | 输入物不同：对方读桌面客户端 Local Storage 里的 token，凭 token 调平台接口拿身份；本项目用浏览器窗口登录后抓 Cookie，浏览器态拿不到 token，也就拿不到邮箱 |
| 无 | 切号注入、机器码管理、用量统计 | 对方的核心价值在「改写本机客户端登录态」，与本项目「本地 Web 管理面板」的定位不同 |

## 适用性核实（2026-12-04，本机 Trae CN 1.107.1）

该项目的核心入口是读 TRAE 客户端 Local Storage 里的 `iCubeAuthInfo.token`。在本机按同一路径核实，结论是当前版本读不到明文：

| 检查项 | 结果 |
| --- | --- |
| 授权信息位置 | `%APPDATA%\Trae CN\User\globalStorage\storage.json`，键为 `iCubeAuthInfo://icube.cloudide`、`iCubeAuthInfo://icube-dc:…`、`iCubeAuthInfo://usertag` |
| 值形态 | 字符串，base64 解码后 1,958 字节，熵 7.91 bits/byte，头 8 字节 `746305100000c0e6`，无任何可读 JSON 片段 |
| webview 存储 | `Local Storage/leveldb`、`Session Storage`、`aha`、`ahanet` 均未检出 `iCubeAuthInfo` 或 `eyJ` 片段 |
| 结论 | 当前版本授权信息是加密二进制，**「读 token 换身份」在本机不成立**；该项目对较早版本或国际版 Trae 是否仍成立，未核实 |

这与 WorkBuddy 桌面端的结论一致：客户端把登录态静态加密，解密钥由运行时持有。差别在于 WorkBuddy 已确认是 AES-256-GCM 信封，TRAE 只确认到「不可读」，加密算法未核实。

## 可借鉴方向

| 方向 | 可行性 | 说明 |
| --- | --- | --- |
| TRAE 账号身份获取改为「token + 平台接口」 | 低 | 可行性依据原为对方 README「Token 添加后自动获取邮箱、用户名、头像」；本机核实后该前提不成立——Trae CN 1.107.1 的 token 是加密二进制，读不到明文（见上节）。除非平台提供授权接口，否则此路不通 |
| 账号卡片展示头像与用户名，而不只是一个标识串 | 中 | 纯展示层改动，但前提是先有身份数据；当前 data 模型只有 `account_identifier` 与 `phone_hint` |
| 切号注入与机器码管理 | 低 | 需要操作本机 Trae 安装与登录态文件，与本项目定位不同，且有违反服务条款风险 |

## 信息来源

- 仓库与统计：https://github.com/Yang-505/Trae-Account-Manager、https://api.github.com/repos/Yang-505/Trae-Account-Manager（2026-12-04）
- 根目录文件与无许可证结论：https://api.github.com/repos/Yang-505/Trae-Account-Manager/contents/（2026-12-04）
- Token 来源与能力清单：https://raw.githubusercontent.com/Yang-505/Trae-Account-Manager/HEAD/README.md（2026-12-04 读取）
- 本项目侧事实：`backend/src/agent_manager/adapters/base.py`（TRAE `login_modes=(external,)`）、`models/account.py`（`account_identifier` / `phone_hint`）、`frontend/electron/login-window.ts`（会话 Cookie 判定）
