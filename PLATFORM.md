# WebUI Auto Test 内部平台插件接入指南

默认使用内部平台打开本地 Windows 文件夹。平台负责交互，Python 和浏览器在本机运行，任务期间保持电脑唤醒。云端执行可选。插件注册由宿主侧维护。

## Windows 本地文件夹快速接入

在平台打开工作目录，建议下设 `runtime`（框架及其 .venv）和 `project`（内网 Git 测试资产）。下面的 PowerShell 命令从 runtime 目录执行。已有 .venv 时先执行最后一行，检查通过即可直接使用。

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\.venv\Scripts\python.exe workflow.py doctor
```

安装前确认 pip 仅配置了批准的内部源。内源缺包时，按目标 Windows 架构和 Python 小版本从内部制品库补齐直接依赖与传递依赖。将完整 wheel 集合放到 `wheels`，用以下命令替代上面的 pip 安装行。不要自动切换公网源或降低依赖版本。

```powershell
.\.venv\Scripts\python.exe -m pip install --no-index --find-links=.\wheels --only-binary=:all: -r requirements.txt
```

默认复用当前用户已安装的 Playwright 浏览器。若使用项目内的 `.browsers` 缓存，在启动平台执行进程前配置 `PLAYWRIGHT_BROWSERS_PATH` 为缓存根目录的绝对路径。普通桌面浏览器安装不能保证 Playwright 可用。先检查 doctor 的 chromium 项，再决定是否需要补装匹配版本。

所有会话使用相同的项目绝对路径和同一个 `.runtime/state.db`。内网 Git 同步资产和评审记录。新克隆的资产库可在根目录执行 `..\runtime\.venv\Scripts\python.exe ..\runtime\webui.py init .` 初始化本机状态，检查生成的 suite.json 并替换示例账号配置。不要提交本地配置、浏览器、.venv、.runtime 和 runs。云端与本机不能共用同一组独占资源，除非另有统一调度。

## 1. 先确定执行位置

```text
平台用户 → Agent 插件（平台身份、需求分析、操作选择）
                 ↓ 平台任务或已注册的内部工具
           平台受管执行节点 → 授权测试环境
                 ├─ 只读 Runtime 与浏览器
                 ├─ 项目 Git 工作区 + 本机持久化状态
                 └─ 证据 → 平台受限产物库 → 返回批次与链接
```

| 平台提供的能力 | 接入方式 | 还需要做什么 |
|---|---|---|
| 可以指定任务镜像或常驻节点，允许启动子进程 | 优先采用平台任务直接运行 CLI | 注册插件操作、挂载工作区、回传报告 |
| 插件只能调用 HTTP 或 MCP 工具 | 由平台管理独立执行服务，插件提交任务后轮询 | 开发服务适配器，落实调用身份、幂等、取消和结果授权 |
| 只能加载提示词，无任务节点和工具 | 可用于需求分析 | 申请平台执行能力后再承诺浏览器测试 |

平台必须允许执行节点访问被测环境。宿主的页面观察工具和 Runtime 的无头浏览器分别验收。若平台规定所有计算必须位于指定容器，外置服务需先确认合规性。

## 2. 分发边界

| 交付物 | 维护者 | 内容与更新周期 |
|---|---|---|
| 插件材料 | 插件开发者 | SKILL.md、PLATFORM.md、接入指引。按宿主规范补注册清单、权限和工具映射。角色或流程变更时更新 |
| 执行节点 | 平台运维 | webui.py、workflow.py、catalog.py、knowledge.py、requirements.txt、三份测试文件及预装依赖。用同一提交构建，按镜像摘要或版本目录发布 |
| 业务资产 | 项目团队 | 内网 Git 保存 assets、reviews、suites、knowledge。回归传入包含审批记录的完整提交号 |
| 本机状态及证据 | 执行节点与平台 | suite.json 保存非敏感资源配置，.runtime 保存 SQLite 和需求快照，runs 保存脚本和证据。按租户隔离、限制读取、设置保留期 |

运行时由平台绑定项目 ID、目录、执行身份和必要的凭据引用。只接受已授权项目和受信提交。模板角色、账号名和 `WEBUI_ACCOUNT` 仅用于调度。评审人字符串不能证明身份。禁止开放任意路径、命令或自动批准接口。Python 脚本可执行代码，应使用隔离节点和最小权限。插件包排除业务数据、运行目录、虚拟环境、浏览器及凭据。

## 3. 节点依赖与离线构建

| 层 | 需要准备的内容 |
|---|---|
| 平台 Agent | 由宿主提供模型和调用权限。CLI 不依赖模型 SDK。只调用远端工具的插件进程无需安装 Python |
| 系统 | Python 3.11+，含 pip、venv、sqlite3，Git 在 PATH。支持子进程、可写临时目录、足够的浏览器共享内存、中文字体和对应系统动态库 |
| Python | requirements.txt 固定 pytest 9.2.0、playwright 1.66.0、pytest-playwright 0.10.0。传递依赖随目标环境解析，当前文件只固定直接依赖 |
| 浏览器 | 使用同一 Playwright 版本配套的 Chromium。构建和运行时均设置 PLAYWRIGHT_BROWSERS_PATH，确保实际运行身份可读取并执行 |
| 项目 | `suite.json`、可访问指定提交的 Git 根目录、可写的 `.runtime` 和 `runs`。完整测试会创建临时 Git 仓库 |

Windows 离线试用包仅在 Windows x64、CPython 3.13 下验证，`offline.py` 仅用于该包。Linux、ARM64 或其他 Python 小版本需要重新构建。在与目标节点相同的系统、架构和 Python ABI 下，从获准的制品源准备依赖。以下为 POSIX 示例，当前目录为 Runtime 根目录，构建环境已配置内网源。

```bash
python3 -m venv .build
.build/bin/python -m pip download --only-binary=:all: -r requirements.txt -d wheels
.build/bin/python -m pip install --no-index --find-links=wheels -r requirements.txt
export PLAYWRIGHT_BROWSERS_PATH="$PWD/browsers"
.build/bin/python -m playwright install chromium
.build/bin/python -m pip freeze > resolved.txt
```

将 wheels、resolved.txt、browsers 与源码版本一同登记，保存文件 SHA-256、系统镜像摘要及许可证清单。浏览器安装需要单独的可用下载源。封闭网络下由构建节点预置浏览器和系统库，再通过内部制品库分发。复制 venv 不能保证跨节点可用。节点镜像构建阶段安装一次，任务执行期间无需公网或安装权限。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --find-links=wheels -r resolved.txt
export PLAYWRIGHT_BROWSERS_PATH="$PWD/browsers"
.venv/bin/python workflow.py doctor
.venv/bin/python -m pytest -q test_runtime.py test_catalog.py test_workflow.py
```

将浏览器路径写入平台任务环境，避免只在构建 shell 生效。`doctor` 成功返回 `ok=true`，失败时退出码 2，检查 `errors`。此检查不会验证业务网络、审批权限或存储持久性。

## 4. 任务与状态契约

首版建议同一资源池绑定一个持久执行节点和一个项目根目录。SQLite 按项目目录协调资源。独立副本各有配额和账号锁，多副本可能同时使用同一账号。不要把 SQLite 放在网络共享盘。临时容器需要稳定的本地卷及单节点调度，跨节点扩容前引入中心协调或严格隔离资源池。

1. 平台把 `project_id` 映射到受控路径，记录 `request_id`、用例集、构建标识、Runtime 版本和资产提交。由适配层持久化请求到批次的映射。同一请求重发时查询已有批次。CLI 本身不提供请求去重，提交结果未知时暂停核对。
2. 以平台执行身份运行 `python webui.py validate-assets P --suite regression --revision SHA`，检查每一项 `review_status` 为 `approved`。P 为项目绝对路径，SHA 为完整提交号。人工批准应独立于执行权限。
3. 平台长任务可运行 `python webui.py run P --suite regression --revision SHA`。标准输出首行是 batch 对象，后续为任务数组。短调用可改用 `submit`，再由平台调度 `work` 消费该项目队列。`work` 不是常驻服务，需平台触发。两种方式选一种，避免重复提交。
4. `python webui.py status P` 返回全项目任务。适配层按授权批次过滤，`spec` 需再次 JSON 解码。脱敏后再返回调用者。取消通过 `cancel P --job ID` 提交请求。平台超时应留出清理时间，强杀后若残留 running 或 held，保留资源并人工核对，不自动重试或释放。
5. `python workflow.py report P BATCH` 生成本机 HTML 和同名 JSON。由平台上传授权产物并映射相对链接。仅上传 HTML 会导致证据链接失效。业务日志和原始快照不得直接返回模型或外部仓库。

## 5. 平台验收和回滚

- 在平台执行节点运行 doctor 和全套测试。记录节点类型、依赖版本、返回码和批次，确认实际执行位置与平台选定的本地或云端环境一致。
- 使用全新测试目录执行 `python webui.py init P` 和 `python webui.py run P`，确认合成页面通过，核对 JUnit、日志、截图和报告访问权限。此步骤只验证基础执行。
- 使用 README 中的独立资产项目验证提交前拦截、已批准版本回放、两个会话的配额和账号隔离。另测平台取消、请求重复、节点重启后的状态查询和越权读取拒绝。
- 升级时先停接新任务，等待执行结束并核对未释放资源。记录旧插件、节点镜像和资产提交，保留状态和证据。回滚前确认数据库格式兼容，再将新任务切回旧版本。

切换云端时再确认节点系统与架构、镜像权限、制品源、任务时限、卷生命周期及报告回传方式。
