# WebUI Auto Test · 内部平台接入

**平台默认打开本地 Windows 工作目录**。建议框架独立安装 .venv，复用已有 Playwright 浏览器。首次安装、内源缺包及内网 Git 项目初始化见 [本地接入指南](PLATFORM.md)。云端节点可选。

## 测试知识库

在 Runtime 目录执行 `python knowledge.py init ../project`，为已有项目生成 `knowledge/`。四个一级目录固定，21 个二级目录是可调整的建议分类。非空知识库只校验，不覆盖或补建。旧库可先在空白项目目录生成模板，再按需合并。

每个小类的 `_category.json` 保存稳定编号和收录范围。内网对齐时可整目录改名或跨大类移动，保留 K01 至 K21，按需修改 scope。执行 `python knowledge.py check ../project` 查看编号与实际路径。四个大类各保留至少一项。条目建议写明来源、适用版本、结论、关联资产和验证日期。代码留在 assets，原始证据留在 runs。只将脱敏知识提交到内网 Git，`python workflow.py search ../project 关键词` 检索已提交内容。

## Windows 单机试用

Windows x64 离线包包含 wheel 和无头 Chromium，另需本机 Git 和 CPython 3.13 x64。在全新解压目录执行 `py -3.13 offline.py`，自动创建虚拟环境、检查依赖并运行全套合成测试。每次打开 PowerShell 后在解压目录设置 `$env:PLAYWRIGHT_BROWSERS_PATH = (Resolve-Path .\.browsers).Path`，用 `.\.venv\Scripts\python.exe` 执行以下 Python 命令。源码仓库不包含这些二进制文件，联网安装见下文。

Agent 入口见 [SKILL.md](SKILL.md)。宿主需能读写本地文件、运行命令，页面观察需要宿主浏览器。CLI 不连接模型。运行 `python workflow.py doctor` 检查浏览器与依赖。验证命令为 `python -m pytest -q test_runtime.py test_catalog.py test_workflow.py`。

## M2：用独立 Git 项目管理评审和回归

安装下方依赖并配置 Git 提交身份后，从 Runtime 仓库运行。示例使用新目录，本地合成页面无需账号密码。

```bash
python webui.py init-assets ../demo-assets
git -C ../demo-assets init
git -C ../demo-assets add assets suites .gitignore
git -C ../demo-assets commit -m "Add form cases"
python webui.py validate-assets ../demo-assets --suite regression
```

人工检查该提交的用例与实现。逐条用对应的 key、评审人和完整 digest 替换示例参数，执行批准命令。两例都批准后再提交 reviews。

```bash
python webui.py approve-case ../demo-assets --case FORM-001-v1 --reviewer REVIEWER --digest DIGEST_1
python webui.py approve-case ../demo-assets --case FORM-002-v1 --reviewer REVIEWER --digest DIGEST_2
git -C ../demo-assets add reviews
git -C ../demo-assets commit -m "Review form cases"
python webui.py validate-assets ../demo-assets --suite regression
python webui.py run ../demo-assets --suite smoke
python webui.py run ../demo-assets --suite regression --revision FULL_COMMIT_ID
```

- `FULL_COMMIT_ID` 替换为包含评审记录的完整提交号。默认读取 HEAD，**未提交的更改不参与校验或执行**。`submit` 同样支持指定套件和提交。
- `suites/*.json` 列出用例版本。按用例 JSON 中的顺序将 pages、aw、flows、scripts 拼成单个 Python 快照，使用同一命名空间，避免重名；通过 `CASE` 读取用例。不要从工作区动态导入依赖。
- 校验输出 `draft`、`approved` 或 `stale`。任一项未批准，整套拒绝入队。依赖或预期变动后为受影响的用例复制新版本，修改文件名、version 和套件引用，提交再评审。保留旧记录。
- `status` 的 `spec` 为 JSON 字符串，包含用例、提交和评审信息。Git 固定声明的资产，不固定本机 suite.json、Python 环境、目标部署或业务数据。只运行可信提交，评审人字段不是身份认证，团队需保护评审记录和分支。

## M1 兼容模式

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
- `work` 只汇报本次进程实际领取的任务。空数组表示未领取任务。等待配额超时且仍有排队任务时，stderr 返回 `queue_wait_timeout` 并以 1 退出。使用 `status` 核对全局结果。
- `held` 原因在任务 `spec` 解码后的 `hold_reason` 字段和报告中。检查快照、pytest 日志和进程状态后再决定如何处理。旧记录可能没有此字段。
- `python workflow.py doctor` 分项检查 Git、依赖和 Chromium。失败时退出码为 2，查看 JSON 中 `errors` 里的错误类型和提示。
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
