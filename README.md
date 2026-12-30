# WebUI Auto Test

**Agent 写测试很快；这条运行时负责让结果可信。**

单机可跑的 WebUI 自动化测试运行时：账号租约与资源互斥、评审签名、Git 提交固定、证据留存。
纯 Python，不调用任何模型，也不要求你换掉现有的 Playwright 脚本。

> 来龙去脉：《[AI 写测试很快，但我不敢信它](https://blog.140.83.85.141.nip.io/articles/ai-writes-tests-runtime/)》

![批次回归报告](docs/screenshot-report.png)

## 十几秒看它在干什么

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
python demo.py                    # 可选 --open 自动打开报告
```

`demo.py` 起一个本地小报销系统（`demo/app`，里面藏了一个边界缺陷），然后走完整条流水线：

```
被测应用  http://127.0.0.1:49165/index.html
评审签署  4 个用例 -> 0c605b87
并发执行  workers=2 accounts=2 suite=regression

  PASSED  EXP-001-v1    300 元常规报销提交后进入待审批  通过
  FAILED  EXP-003-v1    金额恰好 5000 元无需总监审批    断言不符，核对业务预期
  PASSED  EXP-004-v1    金额 5000.01 元触发总监审批     通过
  PASSED  EXP-002-v1    金额为 0 时应拒绝提交           通过

合计 4 个用例：passed 3 / failed 1
报告  .runtime-demo/project/runs/<batch>/report-<id>.html
```

报告是一张自包含的 HTML（上图就是它）：每个用例的结论、诊断、耗时、执行账号、截图，以及可展开的 pytest 日志。

`demo/` 是最小但完整的示范：需求（`REQUIREMENTS.md`）→ 分层资产（pages / aw / flows / scripts）→ 用例 → 套件 → 评审 → 并发执行 → 报告。

## 为什么是"运行时"，不是"又一个 Agent"

让 Agent 直接写 Playwright 脚本、直接跑，做 Demo 没问题。放进一个每天几十条用例、几个人同时在跑的团队里，会周期性地翻三种车：

**1. 并发互相踩。** 两个会话用同一账号登录，A 的操作把 B 踢下线；两个用例同时改同一条数据，断言时红时绿。谁在跑、占了哪个账号、锁了哪些资源，没有一处记着。

**2. Agent 会把 bug 抄成断言。** 需求写"超过 5000 元需总监审批"，页面实现成了 `>= 5000`。Agent 看着页面写预期，写出来就是 `>= 5000` —— 测试全绿，缺陷被固化成了"正确"。**预期必须来自需求，不能来自当前行为。**

**3. 失败了说不清。** 没有当时的脚本、版本、日志和截图；重跑又过了。到底是产品不稳定、用例写错，还是环境问题？只能猜。

## 四条规矩

| 翻车现场 | 这条运行时的回答 |
|---|---|
| 并发踩账号 / 抢数据 | **账号租约 + 资源声明**：每个运行中的任务独占一个账号；用例声明 `shared` / `exclusive` 资源，冲突的任务排队。状态在 SQLite 事务里流转 |
| 把 bug 抄成预期 | **评审签名**：候选用例不能直接跑。`approve-case` 为完整 digest 签名；用例、依赖或预期一改，签名过期（`stale`），必须升版本重新评审。有任何一个未批准，整套拒绝入队 |
| 结果不可复现 | **执行 Git 提交快照**：套件与资产从指定 commit 读出、按顺序拼成单个脚本并算哈希；未提交的修改不参与；执行前再校验一次快照哈希 |
| 不确定的结果 | **`held` 而不是瞎猜**：进程退出码不明确、JUnit 缺失或出错 → 保持 `held`，保留账号和资源占用，等人核对，**绝不自动重跑** |
| 失败没有证据 | 每个任务留下自己的目录：脚本快照、`junit.xml`、`pytest.log`、失败截图 |

## 它由什么组成

```
                    人或 Agent
       探索页面 · 读需求 · 写候选 · 提改进
                        │
   assets/(pages·aw·flows·scripts) · suites/ · reviews/ · knowledge/   ← 全在 Git 里
                        │
                        ▼
        ┌──────────────── webui.py ─────────────────┐
        │  SQLite 状态机                             │
        │  queued → running → passed / failed / held │
        │  账号租约 · shared/exclusive 互斥 · worker 配额 │
        └───────────────────┬───────────────────────┘
                            │ 子进程 pytest（cwd = 该任务的快照目录）
                            ▼
        runs/<batch>/<job>/   快照 · junit.xml · pytest.log · 截图
                            │
                            ▼
        workflow.py report → report-<id>.html（+ 同名 JSON）
```

| 文件 | 做什么 |
|---|---|
| `webui.py` | 调度器与 CLI：`init` / `submit` / `work` / `run` / `status` / `cancel` / `release`，以及资产命令 `validate-assets` / `approve-case` |
| `catalog.py` | 从固定 Git 提交读取套件与资产，拼装脚本、算 digest、判定评审状态 |
| `workflow.py` | Agent 适配层：需求快照 `intake`、检索 `search`、候选 `draft`、报告 `report`、自检 `doctor` |
| `knowledge.py` | 初始化 / 校验 21 个小类的测试知识目录（K01–K21） |
| `SKILL.md` | 交给 Agent 的行为指引：能做什么、不能做什么、什么时候必须停下来问人 |
| `demo.py` + `demo/` | 一键演示：被测小系统 + 一套完整资产 |

## 安装

- Python 3.11 及以上
- Windows / macOS / Linux
- Chromium（由 Playwright 安装）

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
```

需要隔离浏览器缓存时，把 `PLAYWRIGHT_BROWSERS_PATH` 指向项目内目录即可；机器已有浏览器缓存时直接复用。
Windows 离线安装包（含 wheel 与无头 Chromium）与内网部署见 [PLATFORM.md](PLATFORM.md)。

## 快速开始

### 1. 单文件模式（最小可用）

```bash
python webui.py init ./my-test-project
python webui.py run ./my-test-project
python webui.py status ./my-test-project
```

`init` 生成 `suite.json` 和一个可运行的 `test_demo.py`（本地 HTML，不访问外部系统）：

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

- `shared` 与其他任务的 `shared` 兼容，可并行；`exclusive` 与任何任务引用的同名资源互斥。
- 每个运行中的任务独占一个账号，通过环境变量 `WEBUI_ACCOUNT` 传给脚本。
- `submit` 时脚本被复制进任务目录；执行前校验 SHA-256，对不上就 `held`。

### 2. 资产模式（推荐）：评审 → 固定提交 → 回归

```bash
python webui.py init-assets ../demo-assets
git -C ../demo-assets init
git -C ../demo-assets add assets suites .gitignore
git -C ../demo-assets commit -m "Add form cases"
python webui.py validate-assets ../demo-assets --suite regression
```

`validate-assets` 输出每个用例的 `review_status`（`draft` / `approved` / `stale`）与 `digest`。人工核对后逐条签名：

```bash
python webui.py approve-case ../demo-assets --case FORM-001-v1 --reviewer REVIEWER --digest DIGEST_1
python webui.py approve-case ../demo-assets --case FORM-002-v1 --reviewer REVIEWER --digest DIGEST_2
git -C ../demo-assets add reviews
git -C ../demo-assets commit -m "Review form cases"
python webui.py run ../demo-assets --suite regression --revision FULL_COMMIT_ID
```

- 任一项未批准，整套拒绝入队；默认读 `HEAD`，**未提交的更改不参与校验或执行**。
- 用例、依赖脚本或预期变了 → 复制新版本（改文件名、`version` 和套件引用），提交后重新评审；旧版本保留。
- `suites/*.json` 按顺序列出用例版本。执行时把用例 JSON 里的 pages → aw → flows → scripts 按序拼成单个 Python 快照（同一命名空间，避免重名），用 `CASE` 读取用例参数；**不从工作区动态导入依赖**。

一个用例（`demo/project/assets/cases/EXP-003-v1.json`）：

```json
{
  "case_id": "EXP-003",
  "version": 1,
  "title": "金额恰好 5000 元无需总监审批",
  "expected": "规则是「超过 5000 元」才需审批，5000 元整不显示「需总监审批」",
  "steps": [
    "申请人填当前账号，金额 5000",
    "点击提交报销单",
    "核对列表中没有「需总监审批」标记"
  ],
  "source": "REQUIREMENTS.md",
  "input": "5000",
  "amount": 5000,
  "reason": "边界值 5000",
  "valid": true,
  "needs_director": false,
  "pages": ["expense"],
  "aw": ["expense"],
  "flows": ["expense"],
  "script": "check_submit",
  "shared": ["expense-form"],
  "exclusive": []
}
```

### 3. 报告与自检

```bash
python workflow.py report ./my-test-project <batch>
python workflow.py doctor
```

`report` 输出 `report-<id>.html` 与同名 JSON；`failed` 的诊断取自 JUnit 失败信息（如"断言不符，核对业务预期"），`held` 附带 `hold_reason`。`doctor` 分项检查 Git、依赖版本与 Chromium 启动，失败时退出码 2。

### 并发语义（容易踩的几个细节）

- `work` 只汇报**本进程实际领取**的任务；空数组表示没领到。
- 配额满或账号都在忙时，`work` 会等待（最长 120 秒）；超时仍有排队任务则 stderr 返回 `queue_wait_timeout` 并以 1 退出，用 `status` 核对全局结果。
- `run` 新建批次并执行该批次，**不领取其他批次**的任务。
- `cancel` 取消排队任务，或给运行中的任务发停止请求；进程被停掉后任务进 `held`，确认清理完再用 `release` 标记 `interrupted`（不会自动重跑）。

## 测试知识库（K01–K21）

```bash
python knowledge.py init ../my-test-project     # 生成 knowledge/ 骨架；已有非空库只校验，不覆盖
python knowledge.py check ../my-test-project
```

四个一级目录固定：测试业务知识 / 测试模型知识 / 测试执行知识 / 测试质量知识，下分 21 个小类，每个目录的 `_category.json` 里存着稳定编号。**编号跟着目录走**：整目录改名、跨大类移动，`K01–K21` 都不变，`check` 会给出当前编号对应的实际路径。

分类是建议值，可按团队习惯调整；条目写结论、来源、适用版本与验证日期；**凭据不入库**，证据留在 `runs/` 不外发。

## 命令一览

```bash
python webui.py init <project>                                   # 单文件模式初始化
python webui.py init-assets <project>                            # 资产模式骨架（空目录）
python webui.py validate-assets <project> [--suite S]
python webui.py approve-case <project> --case K --reviewer R --digest D
python webui.py submit <project> [--suite S --revision SHA]
python webui.py work <project>
python webui.py run <project> [--suite S --revision SHA]
python webui.py status <project>
python webui.py cancel <project> --job <id>
python webui.py release <project> --job <id> --confirmed-stopped-and-clean

python workflow.py doctor
python workflow.py intake <project> <需求目录>
python workflow.py search <project> <关键词>
python workflow.py draft <project> <snapshot> <plan.json>
python workflow.py report <project> <batch>

python knowledge.py init|check <project>
```

## 状态与数据

- 任务状态：`queued` → `running` → `passed` / `failed` / `held` / `cancelled` / `interrupted`。
- `.runtime/state.db` 是本机调度状态；`runs/<batch>/<job>/` 保存快照、JUnit XML、日志、截图。
- 不确定的退出或结果进 `held`，保留账号与资源占用，等人工核对。
- 不要提交真实账号凭据、内部需求、生产数据或运行证据。运行时会执行项目里的 Python 测试代码，**只跑可信、已评审的脚本**。

## 和 Agent 怎么配合

- [`SKILL.md`](SKILL.md)：给 Agent（或任何会读说明的宿主）的操作手册 —— 探索、提候选、请人评审、执行、报告；以及红线：不改断言、不自动重放结果未知的写操作、不把当前页面行为当预期。
- `workflow.py`：一层很薄的胶水，全程**不调用模型**。模型在宿主那边，这里只负责快照、校验和落盘。
- 平台化分发、离线包与多机部署见 [`PLATFORM.md`](PLATFORM.md)；设计长文见 [`AI_e2e_webuitest.md`](AI_e2e_webuitest.md)；接内部模型平台的记录见 [`DEEPSEEK_INTEGRATION.md`](DEEPSEEK_INTEGRATION.md)。

## 设计取舍

- **不内置 LLM。** 模型会换，运行时不该跟着换。Agent 的输出落成文件（候选、计划、用例），运行时只认文件和 Git。
- **不用数据库存资产。** 资产与评审都在 Git 里：谁改的、改了什么、哪次评审签的是哪一版，`git log` 就是审计日志。
- **宁可不跑。** 状态不确定时 `held` 而不是重试；评审过期时拒绝入队而不是放行。测试系统最值钱的是"信得过"，不是"跑得多"。
- **评审人字段不是身份认证。** 团队要自己保护 `reviews/` 和分支；这是流程约束，不是权限系统。

## 测试

```bash
python -m pytest -q     # 24 条：并发隔离、账号租约、资源锁、快照完整性、评审门禁、报告、demo 端到端
```

## 路线图

- [x] M1 单机 Runtime：多会话调度、账号租约、资源互斥、快照哈希、人工恢复
- [x] M2 资产与评审：Git 固定、digest 签名、套件回归、HTML 报告
- [x] M2.5 一键 demo、知识库骨架、`doctor`、离线安装包
- [x] M3 初版：需求快照 `intake` → 候选 `draft` → 评审 → 执行 → 报告
- [ ] M4 自愈与发布校验：失败归因建议、候选验证次数上限、发布前检查清单
- [ ] 可选：多机共享一套调度、对接平台托管执行节点

## License

[MIT](LICENSE)
