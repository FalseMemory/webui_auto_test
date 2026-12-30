# Changelog

## v0.2.0 — 2026-12-30

首个公开发布版。

### 新增

- `demo.py` + `demo/`：一键演示。起一个带边界缺陷的差旅报销小系统，4 条用例、2 个 worker、2 个账号并发执行，十几秒产出带截图的 HTML 报告
- `workflow.py report` 重做：统计卡片、失败诊断、耗时、执行账号、内嵌截图、可展开的 pytest 日志
- 资产模式下 `suite.json` 不再需要 `cases` 字段（用例由 `suites/*.json` 声明）
- `test_demo.py`：demo 端到端测试
- README 重写：翻车现场 → 四条规矩 → 快速开始 → 设计取舍

### 修复

- `settings()` 在资产项目（存在 `suites/`）里允许省略 `cases`

## v0.1.0 — 2026-12-14

- M1 单机 Runtime：SQLite 状态机、账号租约、`shared`/`exclusive` 资源互斥、快照哈希、`held` 人工恢复
- M2 资产与评审：Git 固定提交、digest 签名、`stale` 判定、套件回归
- 知识库 K01–K21 骨架、`doctor`、Windows 离线安装包
