# Agent Manager 开发设计文档

V1.1 · 正式版

| 项目属性 | 当前信息 |
| --- | --- |
| 文档版本 | V1.1 |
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
3. 查看今日签到状态，支持手动与自动签到。
4. 提供操作记录与异常日志，全部数据保存在本地。

## 1.3 形态与范围

本地桌面应用：Electron 承载窗口与登录态，后端为 FastAPI + SQLite，界面为 Vue 3。不依赖云端服务，不做多用户与鉴权。

| 平台 | 优先级 | 当前状态 |
| --- | --- | --- |
| WorkBuddy | P0 | 账号与登录接入已实现；额度、签到未开始 |
| TRAE Agent | P0 | 账号与登录接入已实现；额度、签到未开始 |
| ZCode / Qoder | P2 | 预留，未接入 |

# 2. 开发进度

## 2.1 阶段进度

| 阶段 | 范围 | 状态 | 完成度 | 说明 |
| --- | --- | --- | --- | --- |
| Phase 1 基础框架 | Vue 3 + FastAPI 骨架、SQLite、前后端通信 | 已完成 | 100% | 六页路由、统一响应、错误出口、构建与接口实测 |
| Phase 2 账号管理 | 增删改查、启用停用、凭据加密、有效性检测 | 进行中 | 约 85% | 仅账号有效性检测未实现，依赖平台接口 |
| Phase 2.5 桌面外壳与登录 | Electron 主进程、便携数据目录、登录窗口、登录会话 | 已完成 | 100% | 两条采集通道均落库；未做凭据有效性校验 |
| Phase 3 WorkBuddy 适配 | 验证、额度、签到 | 未开始 | 0% | 待验证平台接口；有效性检测随此阶段落地 |
| Phase 4 TRAE 适配 | 版本确认、认证、额度、签到 | 未开始 | 0% | 站点与账号体系未确定 |
| Phase 5 统一管理 | 首页汇总、批量刷新与签到、调度、日志 | 未开始 | 约 15% | 首页仅做账号数据聚合 |
| Phase 6 完善发布 | 备份恢复、异常处理、安全检查、测试、启动与打包 | 部分完成 | 约 50% | 启动脚本、PyInstaller、便携 zip、应用图标已就绪；备份、安全检查、自动化测试未做 |

## 2.2 模块状态

| 模块 | 前端 | 后端 | 状态 | 说明 |
| --- | --- | --- | --- | --- |
| 首页总览 | 可用 | 无专用接口 | 部分可用 | 前端聚合账号接口；额度、签到显示「未接入」 |
| 账号管理 | 可用 | 已实现 | 可用 | 增删改查、启用停用、备注、凭据加密；缺有效性检测 |
| 登录与凭据采集 | 可用 | 已实现 | 可用 | 桌面分区窗口登录、Cookie 粘贴；`success` 不代表凭据可用 |
| 额度管理 | 占位 | 无 | 未开始 | 无表、无接口 |
| 签到管理 | 占位 | 无 | 未开始 | 无表、无接口、无调度 |
| 操作日志 | 占位 | 无 | 未开始 | 账号增删改当前也不写日志 |
| 系统设置 | 占位 | 无 | 未开始 | 无 settings 表与配置接口 |

## 2.3 已验证链路

以下为本机实测通过的链路，可作为回归基线：

1. 开发态启动：`scripts/start-dev.cmd` 拉起 Vite、后端（8307）与 Electron 主窗口；关闭窗口后脚本自行退出，端口释放。
2. 账号接口：`POST /api/v1/accounts/list`、`/accounts/platforms` 返回统一结构，启动时按 Model 建表。
3. 打包态启动：PyInstaller onedir + electron-builder 产物可打开窗口，后端托管随包前端，渲染层正常取数。
4. 构建链：`npm run build`（vue-tsc + vite + tsc）通过；便携 zip 可产出。

## 2.4 未开始与阻塞

- 额度、签到、日志、设置无数据表与接口，无调度器（APScheduler 未引入）。
- 账号有效性检测依赖平台接口，未实现。
- 平台适配器目录（`adapters/workbuddy`、`adapters/trae`）尚不存在，仅 `base.py` 的平台声明。

# 3. 系统设计

## 3.1 技术栈

| 模块 | 技术 | 状态 |
| --- | --- | --- |
| 界面 | Vue 3 + TypeScript + Vite + Element Plus | 已使用 |
| 桌面外壳 | Electron（主进程 + preload，登录窗口分区） | 已使用 |
| 后端 | Python + FastAPI + SQLAlchemy | 已使用 |
| 数据库 | SQLite，启动时 `create_all` 建表，无迁移链 | 已使用 |
| 凭据加密 | cryptography（Fernet） | 已使用 |
| 平台调用 | HTTPX | 未引入，Phase 3 加入 |
| 调度 | APScheduler | 未引入，Phase 5 加入 |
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

平台差异集中在 `adapters/base.py` 的静态声明：`login_modes`（manual / cookie / external）与 `capabilities`（login / quota / checkin）。界面按声明渲染登录入口；未登记的平台在创建账号时直接拒绝。

当前两平台均声明了 `quota` 与 `checkin`，但适配器未实现、接口未验证。该声明不得作为能力可用的依据；验证通过前，未验证能力按不具备处理。

## 3.4 前端信息架构

六条路由：`/dashboard`、`/accounts`、`/quotas`、`/checkins`、`/logs`、`/settings`。首页与账号页可用，其余四页复用占位组件并标注所属阶段。

# 4. 数据模型

当前已建三张表；额度、签到、日志、设置四张表随对应能力加入。

## 4.1 accounts

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | TEXT | 主键，UUID |
| platform | TEXT | WorkBuddy / TRAE |
| name | TEXT | 自定义名称 |
| account_identifier | TEXT | 邮箱或平台账号 |
| credential_id | TEXT | 凭据引用，可为空 |
| status | TEXT | ACTIVE / DISABLED / EXPIRED / ERROR / UNKNOWN |
| enabled | BOOLEAN | 是否启用 |
| notes | TEXT | 备注 |
| created_at / updated_at | DATETIME | 创建与更新时间 |

状态当前只能人工修改，没有自动流转；首页「异常账号」按 `EXPIRED` / `ERROR` 统计。

## 4.2 credentials

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | TEXT | 主键 |
| encrypted_data | TEXT | `CredentialPayload` 的 JSON 密文 |
| created_at / updated_at | DATETIME | 时间戳 |

`CredentialPayload` 包含来源（manual / cookie）、手工凭据或 Cookie 字典、localStorage、平台账号标识与 User-Agent、采集时间、过期时间。读取侧只返回摘要（来源、采集时间、是否已录入），任何接口不回传明文。删除账号时同步删除凭据，不保留孤儿密文。

## 4.3 login_sessions

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | TEXT | 主键 |
| platform / account_id | TEXT | 平台与账号 |
| mode | TEXT | manual / cookie / external |
| status | TEXT | pending / awaiting_user / verifying / success / failed / expired |
| failure_reason | TEXT | expired / risk_blocked / credential_invalid / network |
| message | TEXT | 结果描述 |
| expires_at | DATETIME | 过期时间，默认 10 分钟 |
| created_at / updated_at | DATETIME | 时间戳 |

会话只保存过程状态，不保存凭据。终态不可变，超时由读取时兜底改写。`verifying` 保留未用，当前没有有效性探测。

## 4.4 待建表

| 表 | 用途 | 关键字段 |
| --- | --- | --- |
| quota_snapshots | 每次刷新保存一条额度快照 | account_id、quota_type、total、remaining、used、unit、expires_at、fetched_at |
| checkin_records | 签到尝试记录，保留多次结果 | account_id、status、reward_value/unit、source、message、attempted_at |
| operation_logs | 系统操作与异常 | account_id、operation、status、message、created_at |
| settings | 系统配置键值 | key、value、updated_at |

平台未返回的数据允许为空，不推算、不伪造。

# 5. 接口

统一前缀 `/api/v1`，全部 POST，账号与会话标识走查询参数，响应统一为 `{code, message, data}`，HTTP 状态码保持语义值。未登记平台的账号创建直接 400。

## 5.1 已实现

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | /accounts/platforms | 平台清单与能力声明 |
| POST | /accounts/create | 添加账号 |
| POST | /accounts/list | 账号列表 |
| POST | /accounts/get | 账号详情 |
| POST | /accounts/update | 修改账号，可覆盖凭据 |
| POST | /accounts/delete | 删除账号并清理凭据 |
| POST | /logins/start | 发起登录会话 |
| POST | /logins/submit | 提交 Cookie 并写入凭据 |
| POST | /logins/fail | 外壳回报失败或超时 |
| POST | /logins/poll | 查询会话状态 |
| POST | /logins/cancel | 取消会话 |

## 5.2 待实现

| 分组 | 接口 | 依赖 |
| --- | --- | --- |
| 首页 | /dashboard/summary、/dashboard/accounts | 额度与签到数据 |
| 账号 | /accounts/verify | 平台接口 |
| 额度 | /quotas、/accounts/{id}/quota、/accounts/{id}/quota/refresh、/quotas/refresh、/accounts/{id}/quota/history | quota_snapshots、HTTPX |
| 签到 | /checkins、/accounts/{id}/checkin、/checkins/batch、/checkins/history、/checkins/settings、/checkins/settings/save | checkin_records、调度 |
| 日志 | /logs、/logs/detail | operation_logs |

# 6. 安全

已实现：

- 凭据 Fernet 加密落库；密钥存于 `<data>/.secret_key`（权限 600，首次使用自动生成），可由环境变量 `SECRET_KEY` 覆盖。密钥随 `data/` 一起备份，换机后可解密。
- 凭据明文只出现在入参，读取侧仅返回摘要；日志不输出 Token 与 Cookie。
- 仅监听 `127.0.0.1`；开发态 CORS 限定 5173 两个来源。
- 删除账号级联删除凭据。

待完成：签到与凭据修改类接口的请求校验、备份文件的加密与校验、打包侧代码签名。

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
| 5 | 查询 WorkBuddy 额度 | P0 | 未达成 |
| 6 | 查询 TRAE 额度 | P0 | 未达成 |
| 7 | 查看今日签到状态 | P0 | 未达成 |
| 8 | 支持平台的手动签到 | P0 | 未达成 |
| 9 | 批量签到 | P1 | 未达成 |
| 10 | 自动签到 | P1 | 未达成 |
| 11 | 额度历史 | P1 | 未达成 |
| 12 | 操作日志 | P1 | 未达成 |
| 13 | 数据备份恢复 | P1 | 未达成 |

## 8.2 测试现状

仓库无自动化测试。已完成的手工冒烟覆盖：开发态启动与退出、账号接口读写、打包产物启动、构建链。未覆盖：登录窗口实际登录与 Cookie 提交、会话状态机、凭据有效性、异常与超时路径。

# 9. 风险与待确认

1. **平台接口是最大风险**。WorkBuddy 与 TRAE 的额度、签到接口均未验证，不能依据开源项目实现认定可用。WorkBuddy 桌面端登录态为静态加密，无法离线读取 token，只能以会话 Cookie 调接口，需实测。
2. **TRAE 版本与站点未定**，账号体系与签到入口依赖产品版本确认。
3. **凭据可用性未校验**。登录成功仅代表 Cookie 已保存；失效只能在调用平台接口时暴露，届时需补充 `/accounts/verify` 与状态流转。
4. **无自动化测试**，Phase 3 起接口复杂度上升，回归依赖手工验证。
5. **Windows 未签名**，分发时会有系统提示。

# 10. 变更记录

| 版本 | 日期 | 说明 |
| --- | --- | --- |
| V1.1 | 2026-12-04 | 转为正式版：删除初稿的探索性内容与重复章节，聚焦实现与进度；补充 `login_sessions`、`/logins` 接口、桌面外壳、打包与图标、验收与测试现状 |
| V1.0 | 2026-12-03 | 初稿，明确产品方向、功能范围与技术路线 |
