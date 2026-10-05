import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiCases, apiRuns } from "../api/client";
import type { IgnoreRegion, TestCase } from "../api/types";
import { can, useAuth } from "../auth";
import StepsModal from "../components/StepsModal";
import AdvancedOpsModal from "../components/AdvancedOpsModal";
import { Modal, useConfirm, useToast } from "../ui";

const EMPTY_FORM = {
  code: "",
  name: "",
  description: "",
  preconditions: "",
  expectedResult: "",
  priority: "P1" as "P0" | "P1" | "P2",
  url: "",
  viewportWidth: 1920,
  viewportHeight: 1080,
  waitCondition: "networkidle",
  waitSelector: "",
  browsers: "chromium",
};

export default function CaseManage() {
  const { user } = useAuth();
  const toast = useToast();
  const { confirm, confirmElement } = useConfirm();
  const editable = can.managePage(user);

  const [cases, setCases] = useState<TestCase[]>([]);
  const [keyword, setKeyword] = useState("");
  const [form, setForm] = useState(EMPTY_FORM);
  const [showForm, setShowForm] = useState(false);
  const [regionsOf, setRegionsOf] = useState<number | null>(null);
  const [stepsPage, setStepsPage] = useState<TestCase | null>(null);
  const [opsPage, setOpsPage] = useState<TestCase | null>(null);
  const [regions, setRegions] = useState<IgnoreRegion[]>([]);
  const [regionForm, setRegionForm] = useState({ name: "", x: 0, y: 0, width: 0, height: 0 });
  const [runningPage, setRunningPage] = useState<number | null>(null);
  const [editing, setEditing] = useState<TestCase | null>(null);
  const [editForm, setEditForm] = useState(EMPTY_FORM);

  function openEdit(c: TestCase) {
    setEditing(c);
    setEditForm({
      code: c.code,
      name: c.name,
      description: c.description ?? "",
      preconditions: c.preconditions ?? "",
      expectedResult: c.expectedResult ?? "",
      priority: c.priority,
      url: c.url,
      viewportWidth: c.viewportWidth,
      viewportHeight: c.viewportHeight,
      waitCondition: c.waitCondition,
      waitSelector: c.waitSelector ?? "",
      browsers: c.browsers,
    });
  }

  async function onSaveEdit(e: FormEvent) {
    e.preventDefault();
    if (!editing) return;
    try {
      await apiCases.update(editing.id, {
        ...editForm,
        waitSelector: editForm.waitSelector || null,
        description: editForm.description || null,
        preconditions: editForm.preconditions || null,
        expectedResult: editForm.expectedResult || null,
      });
      toast.success("用例已更新");
      setEditing(null);
      load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "更新失败");
    }
  }

  const load = useCallback((kw?: string) => {
    apiCases
      .list(kw)
      .then(setCases)
      .catch((e) => toast.error(e instanceof Error ? e.message : "加载失败"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function onCreate(e: FormEvent) {
    e.preventDefault();
    try {
      await apiCases.create({
        ...form,
        code: form.code || null,
        waitSelector: form.waitSelector || null,
        description: form.description || null,
        preconditions: form.preconditions || null,
        expectedResult: form.expectedResult || null,
      });
      toast.success("用例已创建");
      setForm(EMPTY_FORM);
      setShowForm(false);
      load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "创建失败");
    }
  }

  function onDelete(page: TestCase) {
    confirm({
      title: "删除页面",
      message: `确认删除页面「${page.name}」（${page.code}）？若已有测试记录将无法删除。`,
      confirmText: "删除",
      tone: "danger",
      onConfirm: () => {
        apiCases
          .remove(page.id)
          .then(() => {
            toast.success("已删除");
            load();
          })
          .catch((err) =>
            toast.error(err instanceof Error ? err.message : "删除失败"),
          );
      },
    });
  }

  async function onRun(page: TestCase, browser: string) {
    setRunningPage(page.id);
    try {
      const run = await apiRuns.create(page.id, browser);
      if (run.status === "error") {
        toast.error(`任务 ${run.code}：${run.errorMessage ?? "执行失败"}`);
      } else {
        toast.success(`任务 ${run.code} 完成，状态：${run.status === "diff" ? "发现差异" : "通过"}`);
      }
      load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "执行失败");
    } finally {
      setRunningPage(null);
    }
  }

  async function openRegions(page: TestCase) {
    if (regionsOf === page.id) {
      setRegionsOf(null);
      return;
    }
    try {
      const list = await apiCases.listIgnoreRegions(page.id);
      setRegions(list);
      setRegionsOf(page.id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "加载忽略区域失败");
    }
  }

  async function addRegion(e: FormEvent) {
    e.preventDefault();
    if (regionsOf == null) return;
    try {
      await apiCases.addIgnoreRegion(regionsOf, regionForm);
      setRegions(await apiCases.listIgnoreRegions(regionsOf));
      setRegionForm({ name: "", x: 0, y: 0, width: 0, height: 0 });
      toast.success("忽略区域已添加");
      load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "添加失败");
    }
  }

  async function removeRegion(regionId: number) {
    if (regionsOf == null) return;
    try {
      await apiCases.removeIgnoreRegion(regionsOf, regionId);
      setRegions(await apiCases.listIgnoreRegions(regionsOf));
      toast.success("已移除");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "移除失败");
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <input
            className="input !h-9 !w-60"
            placeholder="搜索用例名称 / URL"
            value={keyword}
            onChange={(e) => {
              setKeyword(e.target.value);
              load(e.target.value);
            }}
          />
        </div>
        {editable && (
          <button className="btn-primary" onClick={() => setShowForm((v) => !v)}>
            + 新建用例
          </button>
        )}
      </div>

      {showForm && editable && (
        <form className="card p-5 grid grid-cols-3 gap-4" onSubmit={onCreate}>
          <label className="text-xs text-sub col-span-1">
            用例编号（可留空自动生成）
            <input className="input mt-1 font-mono" placeholder="留空自动生成 TC-日期-序号" value={form.code}
              onChange={(e) => setForm({ ...form, code: e.target.value })} />
          </label>
          <label className="text-xs text-sub">
            用例名称 *
            <input className="input mt-1" required placeholder="如：登录页视觉校验" value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </label>
          <label className="text-xs text-sub">
            优先级
            <select className="input mt-1" value={form.priority}
              onChange={(e) => setForm({ ...form, priority: e.target.value as "P0" | "P1" | "P2" })}>
              <option value="P0">P0 · 核心链路</option>
              <option value="P1">P1 · 重要功能</option>
              <option value="P2">P2 · 一般/演示</option>
            </select>
          </label>
          <label className="text-xs text-sub col-span-3">
            用例描述
            <textarea className="input mt-1 !h-16 resize-none" placeholder="这条用例校验什么？例如：校验登录页首屏布局与元素位置"
              value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </label>
          <label className="text-xs text-sub">
            前置条件
            <textarea className="input mt-1 !h-16 resize-none" placeholder="如：测试环境已部署最新版本"
              value={form.preconditions} onChange={(e) => setForm({ ...form, preconditions: e.target.value })} />
          </label>
          <label className="text-xs text-sub col-span-2">
            预期结果
            <textarea className="input mt-1 !h-16 resize-none" placeholder="如：首屏与基线一致，输入框/按钮位置无偏移"
              value={form.expectedResult} onChange={(e) => setForm({ ...form, expectedResult: e.target.value })} />
          </label>
          <label className="text-xs text-sub col-span-1">
            被测地址 *
            <input className="input mt-1 font-mono" required placeholder="https://…" value={form.url}
              onChange={(e) => setForm({ ...form, url: e.target.value })} />
          </label>
          <label className="text-xs text-sub">
            视口宽
            <input className="input mt-1" type="number" value={form.viewportWidth}
              onChange={(e) => setForm({ ...form, viewportWidth: Number(e.target.value) })} />
          </label>
          <label className="text-xs text-sub">
            视口高
            <input className="input mt-1" type="number" value={form.viewportHeight}
              onChange={(e) => setForm({ ...form, viewportHeight: Number(e.target.value) })} />
          </label>
          <label className="text-xs text-sub">
            等待条件
            <select className="input mt-1" value={form.waitCondition}
              onChange={(e) => setForm({ ...form, waitCondition: e.target.value })}>
              <option value="load">load</option>
              <option value="networkidle">networkidle</option>
              <option value="selector">selector</option>
            </select>
          </label>
          <label className="text-xs text-sub">
            等待选择器（selector 时）
            <input className="input mt-1 font-mono" placeholder="#app .content" value={form.waitSelector}
              onChange={(e) => setForm({ ...form, waitSelector: e.target.value })} />
          </label>
          <label className="text-xs text-sub">
            浏览器（逗号分隔）
            <input className="input mt-1 font-mono" placeholder="chromium,firefox,webkit" value={form.browsers}
              onChange={(e) => setForm({ ...form, browsers: e.target.value })} />
          </label>
          <div className="flex items-end">
            <button className="btn-primary w-full justify-center">保存用例</button>
          </div>
        </form>
      )}

      <div className="grid grid-cols-3 gap-4">
        {cases.map((p) => {
          const browserList = p.browsers.split(",").map((b) => b.trim()).filter(Boolean);
          // 仅子域名（app.example.com）算占位；example.com 本身是真实站点
          const isPlaceholder = /^(https?:\/\/)?[^/]*\.example\.com(\/|$|:)/.test(p.url);
          return (
            <div key={p.id} className="card p-4 flex flex-col gap-2.5">
              <div className="flex items-start justify-between gap-2">
                <div className="flex flex-col gap-1">
                  <span className="text-sm font-medium text-fg">{p.name}</span>
                  <span className="text-[11px] font-mono text-mute">用例编号 {p.code}</span>
                </div>
                <span
                  className={
                    p.priority === "P0"
                      ? "tag !bg-bad/15 !text-bad"
                      : p.priority === "P1"
                        ? "tag !bg-warn/15 !text-warn"
                        : "tag"
                  }
                >
                  {p.priority}
                </span>
              </div>
              {p.description && (
                <div className="text-xs text-sub leading-relaxed line-clamp-2">{p.description}</div>
              )}
              {(p.preconditions || p.expectedResult) && (
                <div className="text-[11px] text-mute leading-relaxed flex flex-col gap-0.5">
                  {p.preconditions && <span>前置：{p.preconditions}</span>}
                  {p.expectedResult && <span>预期：{p.expectedResult}</span>}
                </div>
              )}
              <div className="text-xs font-mono text-mid break-all">{p.url}</div>
              <div className="flex items-center gap-2 text-xs">
                <span
                  className={
                    p.lastRunStatus === "passed"
                      ? "tag !bg-ok/15 !text-ok"
                      : p.lastRunStatus === "diff"
                        ? "tag !bg-warn/15 !text-warn"
                        : p.lastRunStatus === "error"
                          ? "tag !bg-bad/15 !text-bad"
                          : "tag"
                  }
                >
                  {p.lastRunStatus
                    ? { passed: "通过", diff: "有差异", error: "失败", running: "执行中", pending: "等待" }[
                        p.lastRunStatus
                      ]
                    : "未执行"}
                </span>
                {p.lastDiffRate !== null && (
                  <span className="font-mono text-mute">差异 {(p.lastDiffRate * 100).toFixed(2)}%</span>
                )}
                {p.lastRunAt && <span className="text-mute">{p.lastRunAt.slice(5, 16)}</span>}
              </div>
              {isPlaceholder && (
                <div className="text-xs text-warn bg-primarysoft rounded-lg px-2 py-1.5">
                  ⚠ 演示占位地址，无法截图。请改成真实 URL，或使用百度首页 / Example 静态页 / 腾讯网
                </div>
              )}
              <div className="flex gap-2">
                <span className="tag">{p.viewportWidth}×{p.viewportHeight}</span>
                {browserList.map((b) => (
                  <span key={b} className="tag">{b}</span>
                ))}
              </div>
              <div className="text-[11px] text-mute flex flex-col gap-0.5 border-t border-line pt-2">
                <span>
                  创建：{p.createdByName ?? "-"} · {p.createdAt.slice(0, 16)}
                </span>
                <span>
                  更新：{p.updatedByName ?? p.createdByName ?? "-"} · {p.updatedAt.slice(0, 16)}
                </span>
              </div>
              <div className="flex items-center justify-between text-xs text-mute">
                <span>{p.ignoreRegions.length > 0 ? `忽略区域 ${p.ignoreRegions.length} 处` : "无忽略区域"}</span>
                <span>{p.lastBaselineAt ? `基线 ${p.lastBaselineAt.slice(5, 10)} 更新` : "暂无基线"}</span>
              </div>
              <div className="flex flex-wrap gap-2 pt-1">
                {can.runTest(user) &&
                  browserList.map((b) => (
                    <button
                      key={b}
                      className="btn-primary !h-8 text-xs whitespace-nowrap shrink-0"
                      disabled={runningPage === p.id}
                      onClick={() => onRun(p, b)}
                    >
                      {runningPage === p.id ? "执行中…" : `执行 ${b}`}
                    </button>
                  ))}
                {editable && (
                  <button
                    className="btn-outline !h-8 text-xs whitespace-nowrap shrink-0"
                    onClick={() => openEdit(p)}
                  >
                    编辑
                  </button>
                )}
                <button className="btn-outline !h-8 text-xs whitespace-nowrap shrink-0" onClick={() => openRegions(p)}>
                  忽略区域
                </button>
                <button
                  className={(p.stepCount > 0 ? "btn-primary !h-8 text-xs" : "btn-outline !h-8 text-xs") + " whitespace-nowrap shrink-0"}
                  onClick={() => setOpsPage(p)}
                >
                  高级操作{p.stepCount > 0 ? ` · ${p.stepCount}步` : ""}
                </button>
                <button className="btn-outline !h-8 text-xs whitespace-nowrap shrink-0" onClick={() => setStepsPage(p)}>
                  脚本步骤
                </button>
                {can.deleteAnything(user) && (
                  <button className="btn-outline !h-8 text-xs !text-bad whitespace-nowrap shrink-0" onClick={() => onDelete(p)}>
                    删除
                  </button>
                )}
              </div>

              {regionsOf === p.id && (
                <div className="border-t border-line pt-3 mt-1 flex flex-col gap-2">
                  {regions.map((r) => (
                    <div key={r.id} className="flex items-center justify-between text-xs text-sub">
                      <span className="font-mono">
                        {r.name} ({r.x},{r.y},{r.width}×{r.height})
                      </span>
                      {can.managePage(user) && (
                        <button className="text-bad cursor-pointer" onClick={() => removeRegion(r.id)}>
                          移除
                        </button>
                      )}
                    </div>
                  ))}
                  {regions.length === 0 && <div className="text-xs text-mute">暂无忽略区域</div>}
                  {can.managePage(user) && (
                    <form className="flex gap-2 items-end flex-wrap" onSubmit={addRegion}>
                      <input className="input !h-8 !w-24 text-xs" required placeholder="区域名称"
                        value={regionForm.name}
                        onChange={(e) => setRegionForm({ ...regionForm, name: e.target.value })} />
                      <input className="input !h-8 !w-20 text-xs" type="number" required placeholder="X 坐标" title="区域左上角 X 坐标（像素）"
                        value={regionForm.x}
                        onChange={(e) => setRegionForm({ ...regionForm, x: Number(e.target.value) })} />
                      <input className="input !h-8 !w-20 text-xs" type="number" required placeholder="Y 坐标" title="区域左上角 Y 坐标（像素）"
                        value={regionForm.y}
                        onChange={(e) => setRegionForm({ ...regionForm, y: Number(e.target.value) })} />
                      <input className="input !h-8 !w-20 text-xs" type="number" required placeholder="宽度" title="区域宽度（像素）"
                        value={regionForm.width}
                        onChange={(e) => setRegionForm({ ...regionForm, width: Number(e.target.value) })} />
                      <input className="input !h-8 !w-20 text-xs" type="number" required placeholder="高度" title="区域高度（像素）"
                        value={regionForm.height}
                        onChange={(e) => setRegionForm({ ...regionForm, height: Number(e.target.value) })} />
                      <button className="btn-primary !h-8 text-xs">添加</button>
                    </form>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
      {cases.length === 0 && (
        <div className="card p-10 text-center text-[13px] text-mute">
          暂无用例配置，点击右上角「新建用例」开始
        </div>
      )}
      <Modal
        open={Boolean(editing)}
        width="w-[720px]"
        title={`编辑用例 · ${editing?.name ?? ""}`}
        onClose={() => setEditing(null)}
        footer={
          <>
            <button className="btn-outline" onClick={() => setEditing(null)}>
              取消
            </button>
            <button className="btn-primary" onClick={onSaveEdit}>
              保存修改
            </button>
          </>
        }
      >
        <form className="grid grid-cols-2 gap-3" onSubmit={onSaveEdit}>
          <label className="text-xs text-sub">
            用例编号
            <input className="input mt-1 font-mono" value={editForm.code}
              onChange={(e) => setEditForm({ ...editForm, code: e.target.value })} />
          </label>
          <label className="text-xs text-sub">
            用例名称
            <input className="input mt-1" value={editForm.name}
              onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} />
          </label>
          <label className="text-xs text-sub">
            优先级
            <select className="input mt-1" value={editForm.priority}
              onChange={(e) => setEditForm({ ...editForm, priority: e.target.value as "P0" | "P1" | "P2" })}>
              <option value="P0">P0 · 核心链路</option>
              <option value="P1">P1 · 重要功能</option>
              <option value="P2">P2 · 一般/演示</option>
            </select>
          </label>
          <label className="text-xs text-sub">
            被测地址
            <input className="input mt-1 font-mono" value={editForm.url}
              onChange={(e) => setEditForm({ ...editForm, url: e.target.value })} />
          </label>
          <label className="text-xs text-sub col-span-2">
            用例描述
            <textarea className="input mt-1 !h-16 resize-none" value={editForm.description}
              onChange={(e) => setEditForm({ ...editForm, description: e.target.value })} />
          </label>
          <label className="text-xs text-sub">
            前置条件
            <textarea className="input mt-1 !h-16 resize-none" value={editForm.preconditions}
              onChange={(e) => setEditForm({ ...editForm, preconditions: e.target.value })} />
          </label>
          <label className="text-xs text-sub">
            预期结果
            <textarea className="input mt-1 !h-16 resize-none" value={editForm.expectedResult}
              onChange={(e) => setEditForm({ ...editForm, expectedResult: e.target.value })} />
          </label>
          <label className="text-xs text-sub">
            视口
            <div className="flex gap-2 mt-1">
              <input className="input" type="number" value={editForm.viewportWidth}
                onChange={(e) => setEditForm({ ...editForm, viewportWidth: Number(e.target.value) })} />
              <input className="input" type="number" value={editForm.viewportHeight}
                onChange={(e) => setEditForm({ ...editForm, viewportHeight: Number(e.target.value) })} />
            </div>
          </label>
          <label className="text-xs text-sub">
            等待条件
            <select className="input mt-1" value={editForm.waitCondition}
              onChange={(e) => setEditForm({ ...editForm, waitCondition: e.target.value })}>
              <option value="load">load</option>
              <option value="networkidle">networkidle</option>
              <option value="selector">selector</option>
            </select>
          </label>
          <label className="text-xs text-sub">
            等待选择器
            <input className="input mt-1 font-mono" value={editForm.waitSelector}
              onChange={(e) => setEditForm({ ...editForm, waitSelector: e.target.value })} />
          </label>
          <label className="text-xs text-sub">
            浏览器（逗号分隔）
            <input className="input mt-1 font-mono" value={editForm.browsers}
              onChange={(e) => setEditForm({ ...editForm, browsers: e.target.value })} />
          </label>
        </form>
      </Modal>
      <AdvancedOpsModal
        page={opsPage}
        onClose={() => setOpsPage(null)}
        onSaved={() => {
          toast.success("已更新页面用例脚本");
          load();
        }}
      />
      <StepsModal
        page={stepsPage}
        onClose={() => setStepsPage(null)}
        onSaved={() => load()}
      />
      {confirmElement}
    </div>
  );
}
