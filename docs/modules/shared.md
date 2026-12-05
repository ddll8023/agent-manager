# 公共记录

模块标识：`shared`。返回 [项目结构](../项目结构文档.md)。

本页收录跨模块共用的能力：响应契约、请求层、设计令牌、布局与路由外壳、配置与密钥。按任务读对应小节即可，不需要通读。

## 响应契约与异常出口

`backend/src/agent_manager/api/response.py` 定义唯一的响应形状：

```text
{ code: number, message: string, data: T | null }
```

| 符号 | 用途 |
| --- | --- |
| `success(data, message)` | 成功响应；`code` 固定 200，`data` 放业务对象 |
| `error(message, code)` | 构造错误体；只在处理器内部使用 |
| `register_exception_handlers(app)` | 在 `main.py` 创建 `app` 后立即调用，注册两类处理器 |

处理器的覆盖范围是本文件最容易被误改的地方：

| 异常类型 | 覆盖范围 | 输出 |
| --- | --- | --- |
| `StarletteHTTPException` | `fastapi.HTTPException` 是其子类，一处注册同时覆盖业务 404 与框架级 404/405 | `{code: 状态码, message: detail, data: null}`，HTTP 状态码保持原值 |
| `RequestValidationError` | 请求体/查询参数校验失败（422） | `message` 压成一行，如 `account_identifier: Field required` |

约束：新增路由只需 `raise HTTPException(status_code=…, detail=…)`。若在路由内直接返回 `JSONResponse` 或 `{"detail": …}`，同一接口会出现两种结构，前端拦截器无法统一处理。

## 前端请求层

`frontend/src/api/request.ts` 是唯一出网口，`frontend/src/api/accounts.ts` 在其上做业务封装。

| 符号 | 行为 |
| --- | --- |
| `http` | axios 实例，`baseURL: '/api/v1'`，超时 15s；响应拦截器把非 2xx 的响应体转成 `ApiError` |
| `post<T>(url, payload?, params?)` | 发请求并解包：`code === 200` 返回 `data as T`，否则抛 `ApiError(code, message)` |
| `ApiError` | 携带 `code`（业务码或 HTTP 状态码）与 `message` |

两点约定：所有接口用 POST（后端即如此设计），`account_id` 这类标识通过第三参数 `params` 走查询串；业务失败不会混进 try 之外，调用方 `catch` 到的必然是 `ApiError`。

## 设计令牌与原子类

`frontend/src/styles/tokens.css` 是全部视觉取值的唯一来源，在 `main.ts` 中于 Element Plus 样式之后引入，依靠引入顺序覆盖 EP 的 `:root` 变量。

| 分组 | 内容 |
| --- | --- |
| `--am-*` 令牌 | 背景/面板/边框/三级文字、品牌与状态色（含 `-soft` 底）、平台标识色 `--am-plat-wb/-trae/-neutral`（`neutral` 另带 `-soft` 底，供角标未收录态使用）、圆角、阴影、侧栏宽、过渡时长、字体栈、`--am-form-gap` |
| `--el-*` 覆盖 | `--el-color-primary`、`--el-border-radius-base`，以及 danger / success 的基础色与 light-3/5/9 色阶（EP 的浅色变体是预编译值，只改基色会导致 hover 与浅底出现第二套红/绿） |
| `am-*` 原子类 | `.am-card`、`.am-tag`（含 `--ok/--warn/--err/--mute/--brand`）、`.am-btn`（含 `--primary`）、`.am-table`、`.plat-badge`（平台角标，含 `--wb/--trae`，未收录平台落中性色） |
| 全局基础 | `box-sizing` 归一、`html/body/#app` 高度链、滚动条、`prefers-reduced-motion` 下关闭过渡 |

约束：新页面优先组合 `am-*` 类与令牌；确需新取值时加令牌而不是写死色值，否则 Element Plus 控件与手写区块会出现两套色阶。

## 布局与路由外壳

| 文件 | 职责 |
| --- | --- |
| `frontend/src/layouts/DefaultLayout.vue` | 左侧导航（三组七项，图标为内联 path 数组）、服务状态条、顶栏标题与说明；内容区放 `<router-view>` |
| `frontend/src/router/index.ts` | 七条子路由挂在布局下，`/` 重定向 `/dashboard`，未匹配路径兜底回首页 |
| `frontend/src/stores/index.ts` | 仅导出 Pinia 实例，当前没有定义任何 store，页面状态都在组件内 |

标题与副标题只在一处维护：路由 `meta.title` / `meta.desc`，顶栏读取；导航项文字来自布局内的 `navSections` 常量。两者都改才一致，新增页面需要同时落到这两处。

## 配置与密钥

| 文件 | 内容 |
| --- | --- |
| `backend/src/agent_manager/core/config.py` | `DATABASE_URL`（默认 `sqlite:///./data/agent_manager.db`）、`SECRET_KEY`（默认空）、`SECRET_KEY_FILE`（默认 `./data/.secret_key`） |
| `backend/src/agent_manager/core/security.py` | 密钥解析、Fernet 惰性单例、`encrypt_credential` / `decrypt_credential` |
| `backend/src/agent_manager/db/session.py` | 引擎、`SessionLocal`、`Base`、`get_db()` 依赖 |

密钥按三级回落，任一环节失败都不会写出一份解不开的密文：

```text
环境变量 SECRET_KEY（非空即用）
  → SECRET_KEY_FILE 文件存在则读取
  → 都不存在：Fernet.generate_key() 生成，写入文件并 chmod 0600
  → 解析后立即用 Fernet(key) 试构造，格式非法直接抛 RuntimeError
```

密钥按需解析：`get_fernet()` 首次调用时才读密钥，因此模块导入不会因为密钥缺失而崩。这也意味着只要没有一次加密或解密发生，密钥文件就不会被创建。

密文内容是结构化 JSON，编解码统一在 `services/credentials.py`；`core/security.py` 只提供 Fernet 原语，不感知凭据结构。升级前写入的裸字符串在解码时按 manual 凭据读回，无需迁移数据。

两个容易踩的边界：配置里的相对路径按**进程工作目录**解析，因此独立启动后端时必须从 `backend/` 运行；Electron 启动时会注入 `DATABASE_URL`、`SECRET_KEY_FILE`、`FRONTEND_DIST` 的绝对路径，打包态不依赖工作目录。密钥与数据库必须一起备份，单独拷 `.db` 后换机无法解密已有凭据。

## 启动与工作目录

日常开发只需一个入口：`scripts/start-dev.command`（macOS，可双击）或 `scripts/start-dev.cmd`（Windows）。两者都做工具与依赖检查、5173 端口占用检查，先起 Vite、就绪后编译主进程并启动 Electron；后端由 Electron 主进程 spawn 并回收。

| 侧 | 谁启动 | 依赖的隐含约定 |
| --- | --- | --- |
| Electron 主进程 | `scripts/start-dev.*` | 开发态加载 `http://127.0.0.1:5173`，打包态加载后端托管地址 |
| 后端 | `frontend/electron/backend.ts` | 开发态按平台取 `backend/.venv` 下的解释器（Windows 为 `Scripts/python.exe`，macOS 为 `bin/python`）以 `-m uvicorn` 启动，`PYTHONPATH=backend/src`；数据目录经环境变量注入，不依赖工作目录 |
| 前端 dev server | `scripts/start-dev.*` | `vite.config.ts` 固定 `host: 127.0.0.1`、端口 5173，代理 `/api` → `http://localhost:8307`（不剥离前缀） |
| 独立调试后端 | `cd backend && PYTHONPATH=src uv run uvicorn agent_manager.main:app --port 8307` | `pyproject.toml` 未声明构建后端，src 布局不装包；不传数据目录环境变量时按 cwd 落到 `backend/data/` |

8307 这个端口出现在三处：`electron/backend.ts`、`vite.config.ts` 的 `target`、PyInstaller 入口 `run_server.py` 的默认值。改一处必须同步其余两处，否则前端请求会打到空端口。

出包走 `scripts/package-mac.command`：构建前端与主进程 → PyInstaller onedir → `scripts/package-portable.mjs` 出 zip。仓库没有环境变量文件，其余约定只存在于上述脚本与配置中。

一个容易误判的启动问题：某些宿主（Electron 内嵌终端、部分 IDE 集成终端）会注入 `ELECTRON_RUN_AS_NODE=1`，此时 `electron .` 以纯 Node 模式运行，主进程拿不到 `app` 对象，报 `Cannot read properties of undefined (reading 'isPackaged')`。启动脚本已在拉起 Electron 前 `unset` 该变量；`npm run dev:electron` 经 `frontend/electron/launch.ts` 做同样处理。
