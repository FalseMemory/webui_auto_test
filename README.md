# WebUI Auto Test Runtime（M1）

面向单机多会话的 Python WebUI 自动化测试 Runtime。Agent 可负责探索、生成和分析测试资产，Runtime 负责脚本快照、并发调度、账号租约、资源互斥和结果留存。M1 当前只执行经过审阅的本地 pytest 脚本。

## 环境要求

- Python 3.11 或更高版本
- Windows、macOS 或 Linux
- Playwright 支持的 Chromium 浏览器

## 安装

```bash
python -m venv .venv
# Windows
.venv\\Scripts\\activate
# macOS / Linux
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
```

若需要隔离浏览器缓存，可在安装和执行前设置 `PLAYWRIGHT_BROWSERS_PATH` 指向项目内目录。机器已有浏览器缓存时可直接复用。

## 初始化项目

```bash
python webui.py init ./my-test-project
```

初始化会生成 `suite.json` 与可运行的 `test_demo.py`。示例使用本地 HTML，不访问外部系统。

## 命令

```bash
python webui.py submit ./my-test-project
python webui.py work ./my-test-project
python webui.py run ./my-test-project
python webui.py status ./my-test-project
python webui.py cancel ./my-test-project --job <job-id>
python webui.py release ./my-test-project --job <job-id> --confirmed-stopped-and-clean
```

- `submit` 创建任务批次并排队。
- `work` 消费已排队任务，适合多个终端会话共同使用。
- `run` 创建新批次并执行该批次，不领取其他批次的任务。
- `status` 输出任务状态 JSON。
- `cancel` 取消排队任务，或请求停止运行中的任务。
- `release` 仅在确认该任务的运行进程及子进程均已停止、相关数据已核对后，将 `held` / `running` 任务标记为 `interrupted`。释放不会自动重跑任务。

## 配置

`suite.json` 包含 worker 数、账号、超时和用例资源声明。示例结构如下：

```json
{
  "workers": 2,
  "accounts": ["demo1", "demo2"],
  "timeout": 120,
  "cases": [
    {"script": "test_demo.py", "shared": ["form"], "exclusive": []}
  ]
}
```

脚本名需符合 `test_<名称>.py`。`shared` 与其他任务的 `shared` 兼容，`exclusive` 会与其他任务引用的同名资源互斥。每个运行任务独占一个账号。任务脚本在提交时复制到运行快照，执行时校验 SHA-256。

## 输出与数据

- `.runtime/state.db` 保存调度状态，属于本机运行数据。
- `runs/<batch>/<job>/` 保存脚本快照、JUnit XML、日志及截图证据。
- 任务状态包括 `queued`、`running`、`passed`、`failed`、`held`、`cancelled` 和 `interrupted`。
- 不确定的进程退出或结果会进入 `held`，保留账号和资源占用，等待人工核对。

不要将真实账号凭据、内部需求、生产数据或运行证据提交到公共仓库。Runtime 会执行项目中的 Python 测试代码，只应运行可信且已审阅的脚本。

## 测试

安装依赖及 Chromium 后，在仓库根目录运行：

```bash
python -m pytest -q
```

测试覆盖并发浏览器执行、账号隔离、资源锁、worker 配额、快照完整性、路径校验、取消、人工释放以及历史任务退出码隔离。
