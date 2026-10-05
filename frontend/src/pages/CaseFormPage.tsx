import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { apiCases } from "../api/client";
import type { TestCase } from "../api/types";
import { can, useAuth } from "../auth";
import CaseFormFields, {
  EMPTY_CASE_FORM,
  toCaseForm,
  toPayload,
  validateCaseForm,
  type CaseForm,
} from "../components/CaseFormFields";
import { useToast } from "../ui";

/**
 * 用例新增 / 修改页（整页，不是浮窗）。
 *   /cases/new        新增用例
 *   /cases/:caseId/edit  修改用例
 * 保存后进入用例工作台，便于接着录制脚本 / 执行。
 */
export default function CaseFormPage({ mode }: { mode: "create" | "edit" }) {
  const { caseId } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const { user } = useAuth();
  const editable = can.managePage(user);

  const [form, setForm] = useState<CaseForm>(EMPTY_CASE_FORM);
  const [item, setItem] = useState<TestCase | null>(null);
  const [loading, setLoading] = useState(mode === "edit");
  const [saving, setSaving] = useState(false);
  const [notFound, setNotFound] = useState(false);
  const [errors, setErrors] = useState<Partial<Record<keyof CaseForm, string>>>({});
  const [dirty, setDirty] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (mode !== "edit" || !caseId) return;
    setLoading(true);
    try {
      const list = await apiCases.list();
      const found = list.find((c) => String(c.id) === String(caseId));
      if (!found) {
        setNotFound(true);
        return;
      }
      setItem(found);
      setForm(toCaseForm(found));
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "加载用例失败");
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, caseId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!dirty) return;
    const onBeforeUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [dirty]);

  function cancel() {
    if (dirty && !window.confirm("当前表单有未保存修改，确定离开吗？")) return;
    navigate(item ? `/cases/${item.id}` : "/cases");
  }

  async function submit() {
    const nextErrors = validateCaseForm(form);
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) {
      toast.error("请先修正表单中的错误");
      return;
    }
    setSaving(true);
    setServerError(null);
    try {
      if (mode === "create") {
        const created = await apiCases.create(toPayload(form));
        toast.success(`用例已创建：${created.code}`);
        setDirty(false);
        navigate(`/cases/${created.id}?tab=overview`);
      } else if (item) {
        const updated = await apiCases.update(item.id, toPayload(form));
        toast.success("用例已更新");
        setDirty(false);
        navigate(`/cases/${updated.id}`);
      }
    } catch (e) {
      const message = e instanceof Error ? e.message : "保存失败";
      setServerError(message);
      toast.error(message);
    } finally {
      setSaving(false);
    }
  }
  if (notFound) {
    return (
      <div className="space-y-4">
        <h1 className="text-lg font-semibold text-fg">用例不存在</h1>
        <div className="card p-10 text-center text-[13px] text-mute">
          该用例可能已被删除。
          <div className="mt-3">
            <button className="btn-primary" onClick={() => navigate("/cases")}>
              返回用例管理
            </button>
          </div>
        </div>
      </div>
    );
  }

  const statusText =
    item?.lastRunStatus
      ? { passed: "通过", diff: "有差异", error: "失败", running: "执行中", pending: "等待" }[
          item.lastRunStatus
        ] ?? item.lastRunStatus
      : "未执行";

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-fg">
            {mode === "create" ? "新增用例" : `修改用例 · ${item?.name ?? ""}`}
          </h1>
          <p className="text-xs text-mute mt-0.5">
            {mode === "create"
              ? "第一步填写基本信息与执行配置，创建后进入工作台继续配置步骤、脚本、登录态和忽略区域"
              : "修改后保存，用例脚本与执行配置会立即生效"}
          </p>
        </div>
        <div className="flex gap-2">
          <button
            className="btn-outline"
            onClick={cancel}
          >
            取消
          </button>
          <button
            className="btn-primary"
            disabled={saving || !editable || loading}
            onClick={submit}
          >
            {saving ? "保存中…" : mode === "create" ? "创建用例" : "保存修改"}
          </button>
        </div>
      </div>

      {!editable && (
        <div className="text-xs text-warn bg-primarysoft rounded-lg px-3 py-2">
          当前角色（{user?.roleLabel ?? user?.role}）仅可查看，创建 / 修改用例需测试工程师或测试 Lead
        </div>
      )}

      {serverError && (
        <div role="alert" className="rounded-lg border border-bad/30 bg-bad/10 px-3 py-2 text-xs text-bad">
          保存失败：{serverError}
        </div>
      )}

      {loading ? (
        <div className="card p-10 text-center text-[13px] text-mute">加载中…</div>
      ) : (
        <>
          <section className="card p-5 space-y-3">
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-medium text-fg">{mode === "create" ? "第一步 · 基本信息与执行配置" : "基本信息与执行配置"}</h2>
              <span className="text-[11px] text-mute">用例编号 / 名称 / 描述 / 前置条件 / 预期结果 / 优先级</span>
            </div>
            <CaseFormFields form={form} onChange={(next) => { setForm(next); setDirty(true); setErrors({}); }} errors={errors} />
          </section>

          {mode === "edit" && item && (
            <>
              <section className="card p-5 space-y-3">
                <h2 className="text-sm font-medium text-fg">用例脚本</h2>
                <p className="text-xs text-mute">
                  脚本（操作步骤 / 手写代码 / AI 生成）独立在用例工作台维护，当前共 {item.stepCount} 步
                  {item.customCode ? "，含手写脚本" : ""}。
                </p>
                <button
                  className="btn-primary !h-8 text-xs"
                  onClick={() => navigate(`/cases/${item.id}?tab=script`)}
                >
                  前往编辑用例脚本
                </button>
              </section>

              <section className="card p-5 space-y-3">
                <h2 className="text-sm font-medium text-fg">执行结果与人员信息</h2>
                <div className="grid grid-cols-4 gap-3 text-xs">
                  <div>
                    <div className="text-mute">执行结果</div>
                    <div className="text-fg mt-1">
                      {statusText}
                      {item.lastDiffRate !== null && (
                        <span className="font-mono text-mute ml-1">
                          差异 {(item.lastDiffRate * 100).toFixed(2)}%
                        </span>
                      )}
                    </div>
                  </div>
                  <div>
                    <div className="text-mute">最近执行时间</div>
                    <div className="text-fg mt-1 font-mono">{item.lastRunAt ?? "-"}</div>
                  </div>
                  <div>
                    <div className="text-mute">创建人 / 创建时间</div>
                    <div className="text-fg mt-1">
                      {item.createdByName ?? "-"}
                      <span className="text-mute ml-1 font-mono">{item.createdAt}</span>
                    </div>
                  </div>
                  <div>
                    <div className="text-mute">更新人 / 更新时间</div>
                    <div className="text-fg mt-1">
                      {item.updatedByName ?? item.createdByName ?? "-"}
                      <span className="text-mute ml-1 font-mono">{item.updatedAt}</span>
                    </div>
                  </div>
                </div>
              </section>
            </>
          )}
        </>
      )}
    </div>
  );
}











