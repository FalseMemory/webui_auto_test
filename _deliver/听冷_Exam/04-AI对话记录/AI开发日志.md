# AI 开发日志（开发过程纪要）

> 工具：WorkBuddy（丛雨）· 协作人：听冷　|　周期：2026-09-08 ~ 2026-09-09

## 开发模式

视觉优先推进：先用 Ardot 产出 7 张高保真设计稿并人工验收 → 由设计稿反推数据模型与接口契约 → 前端按稿 1:1 实现 → 后端补齐并联通 → 每阶段实测验证 → pytest/Allure 兜底 → 打包交付。

## 里程碑

| 阶段 | 内容 |
|------|------|
| P0 | 7 页面设计稿（登录/看板/页面管理/对比审核/测试报告/缺陷管理/统计导出）验收通过 |
| P1 | 前后端骨架：FastAPI(8002)+React19(5173)，7 表数据模型，JWT+RBAC，登录防爆破；冒烟全绿 |
| P2 | Playwright chromium 接入（官方 CDN 卡死改走 npmmirror 镜像），截图服务 + 多浏览器/视口/登录态 |
| P3 | Pillow 像素 diff：32px 网格 BFS 聚类差异区域、严重度判定、红框标注图、忽略区域遮罩 |
| P4 | 审核闭环联调：标记缺陷自动建单、接受新基线更新；缺陷状态机重构为 待处理→修复中→待回归→已关闭 |
| P5 | pytest+Allure 52 条用例全绿；交付打包 |

## 用户反馈迭代记录（共 14 项）

1. 忽略区域输入框加中文提示（X/Y/宽/高）
2. 测试报告导出按钮对非 Lead 降级可见 + 引导提示
3. 登录页新增演示账号提示框（点击自动填充）
4. 对比与审核页：执行记录 Tab、字段化列表（编号/任务/页面/浏览器/视口/差异率）、多维筛选、分页
5. 报告导出 401 修复（`<a>` 下载无 Authorization 头 → ?token= 兜底）
6. 缺陷管理浏览器原生弹窗替换为统一风格自定义 Modal
7. 统计导出页补导出按钮（stats 专用 CSV/Excel 双 Sheet）
8. start.bat 后端启动失败：链式 cmd /k 引号命令脆弱 → 拆独立启动脚本 + 报错暂停可见
9. bat 中文乱码：UTF-8 BOM + chcp 方案在复杂脚本失效 → 全部改 GBK 编码根治
10. 对比列表任务编号 undefined：运行信息改由后端 DiffOut 直出
11. 尺寸 undefined×undefined：同上根因
12. 基线截图为空：diff 执行未登记 baseline 记录（404 根因）+ 历史 current 回退补建 + 前端失败提示
13. 页面下拉筛选无效：page_id 参数缺 Query(alias="pageId")
14. 缺陷状态机按业务要求重构（修复完成→待回归→验证通过关单）

## 关键踩坑与决策（摘要）

- FastAPI response_model 按 alias 序列化：所有 Out 模型必须统一挂 to_camel，内嵌手写 dict 键名同步 camelCase；查询参数 camelCase 必须 Query(alias=...)。
- SQLAlchemy 跨 Session 修改需 db.merge(run) 才落库；异常分支设置状态后必须 commit。
- 基线查找要认 baseline.png 且排除当前 run 目录。
- Playwright 官方 CDN 拉不动时用 `PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright`。
- Windows bat：中文系统一律 GBK 编码无 BOM 不写 chcp（UTF-8+chcp 在复杂脚本会因字节偏移错乱而碎行）。
- `<img>`/`<a>` 无法带 Header：下载/图片类接口统一支持 ?token= 查询参数鉴权。
