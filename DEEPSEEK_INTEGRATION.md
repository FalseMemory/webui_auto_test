# WebUI Auto Test 与 Agent 集成说明

## 在内部平台执行

请先读取 [平台接入说明](PLATFORM.md)。识别宿主的执行方式和依赖来源。使用平台分配的解释器、运行目录及项目标识。环境检查、合成示例、正式测试均在平台执行节点运行。仅支持远程工具的平台需要对接内部执行服务。当前默认节点是平台打开的本地 Windows 工作目录。优先使用 Runtime 的 .venv 和本机已有的 Playwright 浏览器。内源缺包时报告缺失版本，使用获准的离线 wheel 补齐。

平台部署跳过第 4 节的公网安装流程与第 10 节的单机提示词。建议把下面这段交给平台 Agent。

> 请先识别平台是否允许启动 Python、Git 和无头 Chromium，是否提供持久化项目目录或内部任务服务。列出已有能力和缺口。仅在平台授权节点使用预装环境执行 `python workflow.py doctor`，返回分项结果。通过后在独立临时目录运行合成示例，报告节点类型、批次、任务状态与平台内证据位置。不要访问真实系统、下载公网依赖或修改全局环境。

## 独立试用与 CLI 参考

**内网试用版** 请先按 [README](README.md) 选择离线包或源码安装，再读取 [SKILL.md](SKILL.md) 进行需求处理、检索与报告。下方第 10 节仅适用于联网源码安装。完整验收还需运行 test_workflow.py。

**M2 资产接口**：下方 M1 流程保留用于安装冒烟。正式资产项目需安装 Git，按 [README](README.md) 的 M2 示例操作，禁止自动代替用户批准。先读取指定提交及 `validate-assets` 输出，展示用例步骤、预期、资源、依赖实现和 digest；用户明确批准后才可逐条 `approve-case`。提交 reviews 后重新校验，按包含评审记录的完整提交号执行 `run --suite regression --revision ...`。校验命令成功并不代表所有用例已批准。未提交的内容不会生效。`run` 的标准输出先是 batch 对象，之后是任务数组，分别解析；`spec` 还需一次 JSON 解码。安装验收在 Runtime 仓库运行 `python -m pytest -q test_runtime.py test_catalog.py`，无需使用真实业务材料。

## 1. 项目定位

`webui_auto_test` 提供单节点 WebUI 自动化测试 Runtime、版本化资产与 Agent 工作流。以下介绍 M1 兼容命令。

它负责确定性执行工作，包括：

- 管理测试任务队列
- 在 SQLite 中保存任务状态
- 为任务分配独占测试账号
- 按 `shared` / `exclusive` 资源声明协调并发
- 为每个任务保存独立脚本快照
- 执行前校验脚本 SHA-256
- 使用 pytest 和 Playwright 执行浏览器测试
- 保存 JUnit XML、pytest 日志和截图证据
- 在取消、超时、进程异常或结果不确定时进入 `held`
- 通过人工确认后将任务释放为 `interrupted`

它暂时不负责：

- 理解自然语言需求
- 自主探索业务系统
- 调用大模型生成测试用例
- 管理企业知识库
- 提供 Web 管理界面
- 保存真实业务账号密码

这些工作由 Agent、知识库和宿主环境承担。Runtime 是 Agent 可以调用的稳定执行层。

## 2. Agent 与 Runtime 的职责分工

推荐把整个系统分成两层。

### Agent 层

Agent 负责理解和决策：

1. 读取需求文档、接口说明、页面说明和已有测试资产。
2. 根据 URL 探索系统，识别页面、业务流程和用户单步操作 AW。
3. 生成或修改经过评审的 pytest + Playwright 脚本。
4. 为每条用例声明资源依赖。
5. 调用 Runtime 提交测试任务。
6. 读取状态、JUnit 结果、日志和截图。
7. 对失败进行分类和分析。
8. 只有在证据充分时提出脚本修复建议，不得为了通过测试而删除断言、吞掉异常或降低校验标准。

### Runtime 层

Runtime 负责执行和保护：

1. 固定 worker 数量，限制单机并发。
2. 使用 SQLite 事务协调多个 Agent 会话。
3. 为并发任务分配不同账号。
4. 阻止互斥资源同时运行。
5. 保存提交时的脚本快照，防止执行期间源文件变化。
6. 在结果不确定时保留任务占用，避免自动误重跑非幂等操作。
7. 输出机器可读的 JSON 状态和测试证据。

核心原则是 Agent 可以提出测试意图，Runtime 决定任务能否安全执行。

## 3. 当前 M1 的集成方式

M1 采用命令行集成。Agent 通过宿主的命令执行能力调用 `webui.py`，不需要直接导入 Python 模块，也不需要给 Runtime 增加大模型 SDK。

项目入口命令如下：

```text
python webui.py init <project>
python webui.py submit <project>
python webui.py work <project>
python webui.py run <project>
python webui.py status <project>
python webui.py cancel <project> --job <job-id>
python webui.py release <project> --job <job-id> --confirmed-stopped-and-clean
```

命令输出是 JSON，Agent 应优先读取 JSON，不要依赖人类格式化文本。

## 4. 安装步骤

### 4.1 获取项目

```bash
git clone https://github.com/FalseMemory/webui_auto_test.git
cd webui_auto_test
```

如果机器已经存在旧版本，请先确认当前目录就是要替换的测试 Runtime 仓库。当前 `main` 已经是 M1 版本。

### 4.2 创建 Python 环境

Windows PowerShell：

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m playwright install chromium
```

Windows CMD：

```bat
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m playwright install chromium
```

macOS / Linux：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m playwright install chromium
```

如果安装环境已经有兼容的 Playwright Chromium，可以复用现有浏览器缓存。

### 4.3 初始化一个测试项目

Windows PowerShell 或 CMD 的实际写法如下：

```powershell
.venv\Scripts\python.exe webui.py init .\demo-project
```

初始化后会生成：

```text
demo-project/
├── suite.json
├── test_demo.py
├── .gitignore
└── .runtime/
    └── state.db
```

然后执行合成示例：

```powershell
.venv\Scripts\python.exe webui.py run .\demo-project
```

预期结果是任务状态为 `passed`，并在 `demo-project/runs/<batch>/<job>/` 下生成 JUnit XML、日志和截图证据。

## 5. Agent 的推荐工作流

### 5.1 没有需求时进行探索

Agent 接收一个 URL 后，可以：

1. 使用浏览器工具打开 URL。
2. 观察页面结构、导航、表单和提示信息。
3. 把稳定的页面对象和用户单步操作整理成测试资产。
4. 把多个 AW 组合为业务流程。
5. 编写初始 pytest + Playwright 用例。
6. 将脚本放入测试项目，并等待人工评审。

探索阶段产生的脚本不能直接视为已批准回归脚本。应保留原始探索证据和候选版本，评审通过后再提交到 Runtime。

### 5.2 收到需求后生成用例

1. 用户把需求文档放入需求目录。
2. Agent 读取需求和已有测试资产。
3. Agent 识别受影响的业务流程。
4. Agent 生成或更新用例脚本。
5. Agent 为每条用例填写 `shared` 和 `exclusive` 资源。
6. 用户评审用例、步骤和断言。
7. 评审通过后执行 `submit` 或 `run`。

### 5.3 开发完成后执行

单个 Agent 会话执行当前批次：

```powershell
.venv\Scripts\python.exe webui.py run .\demo-project
```

多个 Agent 会话共同消费已经提交的任务：

```powershell
.venv\Scripts\python.exe webui.py work .\demo-project
```

多个会话可以同时运行 `work`。Runtime 会使用 SQLite 事务、账号和资源锁协调任务。

### 5.4 版本结束前回归

回归时应重新提交已评审脚本，生成新的 batch：

```powershell
.venv\Scripts\python.exe webui.py run .\demo-project
```

不要直接修改 `runs/` 中的历史快照。若测试意图、预期结果或关键步骤发生变化，应更新源脚本并重新评审。

## 6. `suite.json` 配置

示例：

```json
{
  "workers": 2,
  "accounts": ["demo1", "demo2"],
  "timeout": 120,
  "cases": [
    {
      "script": "test_demo.py",
      "shared": ["form"],
      "exclusive": []
    }
  ]
}
```

字段说明：

| 字段 | 含义 |
| --- | --- |
| `workers` | 本项目单次最多同时运行的任务数，M1 上限为 16 |
| `accounts` | 可分配给测试任务的账号标识。M1 只向脚本注入 `WEBUI_ACCOUNT`，不会保存密码 |
| `timeout` | 单个任务的最大执行秒数 |
| `cases` | 要执行的测试脚本和资源声明 |
| `script` | 必须是项目根目录下形如 `test_xxx.py` 的文件 |
| `shared` | 任务读取或使用的共享资源 |
| `exclusive` | 任务需要独占的资源 |

资源锁的判断规则：

- 两个任务只使用相同 `shared` 资源时，可以并发。
- 任一任务的 `exclusive` 与另一任务的 `shared` 或 `exclusive` 重叠时，不能并发。
- 修改同一业务数据、清理同一租户或使用同一全局配置时，应声明 `exclusive`。

## 7. 状态处理要求

Agent 读取 `status` 后按以下方式处理：

- `queued`：等待 Runtime 领取。
- `running`：正在执行，不要重复提交同一任务。
- `passed`：执行成功，可读取 JUnit、日志和截图。
- `failed`：断言或业务校验失败，应分析证据。
- `held`：进程异常、超时、取消或结果不确定。必须先核对进程和业务数据。
- `cancelled`：排队任务已取消。
- `interrupted`：人工确认后释放，表示本次执行停止，不代表通过。

`held` 任务不能直接自动重试。人工确认相关进程已经停止、数据已经核对后，才允许执行：

```powershell
.venv\Scripts\python.exe webui.py release .\demo-project --job <job-id> --confirmed-stopped-and-clean
```

释放只会标记为 `interrupted`，不会自动重新执行。是否重新执行应由 Agent 根据业务幂等性和人工判断决定。

## 8. Agent 读取结果的建议

每次执行完成后，Agent 应：

1. 调用 `status` 获取任务状态。
2. 找到对应的 `runs/<batch>/<job>/` 目录。
3. 读取 `junit.xml` 判断具体测试结果。
4. 读取 `pytest.log` 了解启动错误、超时和浏览器错误。
5. 查看 `evidence/` 或截图文件。
6. 将结果分类为通过、断言失败、环境阻塞、结果不确定或脚本错误。
7. 汇报 batch、job、状态、失败测试、证据位置和建议。

Agent 不应只依据命令退出码给出业务结论。

## 9. 当前限制

M1 为可运行的执行内核，安装成功不等于已经完成完整 Agent 产品。以下能力需要后续版本补充：

- Agent Skill 或 MCP 封装
- 需求文档到用例的自动生成流程
- 页面对象、AW、业务流程和用例资产目录
- 团队共享知识库和 Git 资产发布流程
- Web 管理界面
- 测试账号服务或安全凭证注入
- 失败分析与安全自愈策略
- 内外网不同宿主的适配层

安装阶段只需先让 CLI、Playwright Chromium 和示例用例跑通。后续再把这些命令封装为 Agent 工具。

## 10. 可直接交给 DeepSeek 的安装任务

请将下面整段交给 DeepSeek Agent：

```text
请在当前机器安装并验证 GitHub 项目 https://github.com/FalseMemory/webui_auto_test 。

项目是 Python WebUI 自动化测试 Runtime，当前版本 M1。请严格按以下顺序操作：

1. 克隆仓库到合适的工作目录。如果目录已存在，请先检查远端、分支和当前版本，不要误用旧项目。
2. 创建项目虚拟环境 `.venv`。
3. 安装 `requirements.txt`。
4. 安装 Playwright Chromium。
5. 执行 `python webui.py init <临时示例目录>`。
6. 执行 `python webui.py run <临时示例目录>`。
7. 检查命令输出中的任务状态必须为 `passed`。
8. 检查 `runs/<batch>/<job>/` 下存在 JUnit XML、pytest 日志和截图证据。
9. 执行 `python -m pytest -q`，测试必须全部通过。
10. 汇报 Python 版本、安装目录、测试结果、示例 batch/job 和任何阻塞点。

不要把真实账号、密码、公司内部 URL、需求文档、业务数据或测试截图提交到公共 GitHub。
不要修改测试断言来规避失败。
不要自动释放 `held` 任务。遇到 `held` 时先停止并报告任务 ID，等待人工确认进程和业务数据已经核对。

安装验证通过后，说明以下三条命令的用途：
- `python webui.py run <project>` 创建并执行新批次
- `python webui.py work <project>` 消费其他会话已提交的任务
- `python webui.py status <project>` 查看状态
```

## 11. 后续正式集成建议

当 M1 验证稳定后，可以给 Agent 增加一个薄封装层，提供以下工具：

- `init_test_project`
- `submit_reviewed_cases`
- `run_batch`
- `work_queue`
- `get_run_status`
- `read_run_artifacts`
- `cancel_run`
- `release_held_run`

封装层只负责参数校验、命令调用和 JSON 转换。并发、资源锁、快照校验和状态迁移继续由 `webui.py` 负责，避免 Agent 自己实现调度逻辑。
