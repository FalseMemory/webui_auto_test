import { useEffect, useRef, useState } from "react";
import { apiOps } from "../api/ops";
import { apiCases } from "../api/client";
import type { AiSettings, TestCase, PageStepIn } from "../api/types";
import { useAuth } from "../auth";
import { Modal, useToast } from "../ui";

type Tab = "record" | "script" | "ai";

const TABS: { key: Tab; label: string; hint: string }[] = [
  { key: "record", label: "① 录制", hint: "像真人一样点页面，后端自动记录每一步" },
  { key: "script", label: "② 手写 + 调试", hint: "直接写 Playwright 代码，可反复调试后再保存" },
  { key: "ai", label: "③ AI 生成", hint: "描述你的操作，由 AI 转成结构化步骤" },
];

const ACTION_LABEL: Record<string, string> = {
  click: "点击",
  dblclick: "双击",
  hover: "悬停",
  fill: "输入",
  press: "按键",
  select: "下拉选择",
  check: "勾选",
  scroll: "滚动",
  wait_for: "等待元素",
  wait: "等待",
};

function StepList({
  steps,
  onRemove,
}: {
  steps: PageStepIn[];
  onRemove?: (i: number) => void;
}) {
  if (steps.length === 0)
    return <div className="text-xs text-mute py-3 text-center">还没有步骤</div>;
  return (
    <div className="flex flex-col gap-1.5">
      {steps.map((s, i) => (
        <div
          key={i}
          className="flex items-center gap-2 text-xs px-2 py-1.5 rounded-lg bg-soft border border-line"
        >
          <span className="tag font-mono">#{i + 1}</span>
          <span className="text-fg">{ACTION_LABEL[s.action] ?? s.action}</span>
          {s.selector && <span className="font-mono text-mid truncate">{s.selector}</span>}
          {s.value && <span className="text-sub truncate">值：{s.value}</span>}
          {s.optional && <span className="tag">可选</span>}
          {onRemove && (
            <button
              className="ml-auto text-bad cursor-pointer"
              onClick={() => onRemove(i)}
            >
              移除
            </button>
          )}
        </div>
      ))}
    </div>
  );
}

export default function AdvancedOpsModal({
  page,
  onClose,
  onSaved,
}: {
  page: TestCase | null;
  onClose: () => void;
  onSaved: (msg: string) => void;
}) {
  const { user } = useAuth();
  const toast = useToast();
  const [tab, setTab] = useState<Tab>("record");

  // ---------- 录制 ----------
  const [sid, setSid] = useState<string | null>(null);
  const [recUrl, setRecUrl] = useState("");
  const [recSteps, setRecSteps] = useState<PageStepIn[]>([]);
  const [clickMode, setClickMode] = useState(true);
  const [sel, setSel] = useState("");
  const [text, setText] = useState("");
  const [keyName, setKeyName] = useState("Enter");
  const [busy, setBusy] = useState(false);
  const imgRef = useRef<HTMLImageElement>(null);
  const shotTimer = useRef<number | null>(null);

  // ---------- 手写 ----------
  const [code, setCode] = useState("");
  const [dbg, setDbg] = useState<{
    ok: boolean;
    log: string;
    error: string | null;
    screenshot: string | null;
  } | null>(null);
  const [parseResult, setParseResult] = useState<{
    steps: PageStepIn[];
    warnings: string[];
  } | null>(null);

  // ---------- AI ----------
  const [ai, setAi] = useState<AiSettings | null>(null);
  const [trace, setTrace] = useState("");
  const [aiSteps, setAiSteps] = useState<PageStepIn[] | null>(null);
  const [apiKey, setApiKey] = useState("");

  useEffect(() => {
    if (!page) return;
    apiOps
      .readScript(page.id)
      .then((r) => setCode(r.code))
      .catch(() => {});
    apiOps
      .aiSettings()
      .then(setAi)
      .catch(() => {});
    return () => {
      if (shotTimer.current) window.clearInterval(shotTimer.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page?.id]);

  // 录制画面轮询
  useEffect(() => {
    if (!sid || tab !== "record") return;
    const tick = () => {
      if (imgRef.current) {
        imgRef.current.src = apiOps.recorderShot(sid) + `&t=${Date.now()}`;
      }
    };
    tick();
    shotTimer.current = window.setInterval(tick, 900);
    return () => {
      if (shotTimer.current) window.clearInterval(shotTimer.current);
    };
  }, [sid, tab]);

  async function startRecord() {
    if (!page) return;
    setBusy(true);
    try {
      const r = await apiOps.recorderStart(page.id);
      setSid(r.sessionId);
      setRecUrl(r.url);
      setRecSteps([]);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "启动录制失败");
    } finally {
      setBusy(false);
    }
  }

  async function stopRecord(save: boolean) {
    if (!sid) return;
    const cur = sid;
    setSid(null);
    try {
      if (save) {
        const r = await apiOps.recorderSave(cur);
        toast.success(`已保存 ${r.saved} 条步骤`);
        onSaved(`已保存 ${r.saved} 条录制步骤`);
      } else {
        await apiOps.recorderClose(cur);
      }
    } catch {
      /* 会话可能已过期 */
    }
  }

  async function onCanvasClick(e: React.MouseEvent<HTMLImageElement>) {
    if (!sid || !clickMode) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const x = (e.clientX - rect.left) / rect.width;
    const y = (e.clientY - rect.top) / rect.height;
    try {
      const r = await apiOps.recorderClick(sid, x, y);
      setRecSteps((prev) => [...prev, r.step]);
      setSel(r.resolved.selector);
      if (r.needInput) {
        setClickMode(false);
        toast.success("已记录点击，识别到输入框，请填写内容后点「输入」");
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "点击失败");
    }
  }

  async function doType() {
    if (!sid || !sel) return;
    try {
      const r = await apiOps.recorderType(sid, sel, text);
      setRecSteps((prev) => [...prev, r.step]);
      setText("");
      setClickMode(true);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "输入失败");
    }
  }

  async function doKey() {
    if (!sid) return;
    try {
      const r = await apiOps.recorderKey(sid, keyName, sel || undefined);
      setRecSteps((prev) => [...prev, r.step]);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "按键失败");
    }
  }

  async function doDebug() {
    if (!page) return;
    setBusy(true);
    try {
      const r = await apiOps.debugScript(page.id, code);
      setDbg(r);
      if (r.ok) toast.success("调试通过");
      else toast.error("调试失败，见右侧错误信息");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "调试请求失败");
    } finally {
      setBusy(false);
    }
  }

  async function saveScript() {
    if (!page) return;
    try {
      await apiOps.saveScript(page.id, code);
      toast.success("自定义脚本已保存，将在每次截图前执行");
      onSaved("自定义脚本已保存");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "保存失败");
    }
  }

  async function doParse() {
    try {
      const r = await apiOps.parseCode(code);
      setParseResult({ steps: r.steps, warnings: r.warnings });
      toast.success(`解析出 ${r.steps.length} 条步骤`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "解析失败");
    }
  }

  async function applySteps(steps: PageStepIn[], from: string) {
    if (!page) return;
    try {
      await apiCases.saveSteps(page.id, steps);
      toast.success(`已把${from}的步骤写入该用例`);
      onSaved(`已应用 ${steps.length} 条步骤`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "保存失败");
    }
  }

  async function saveAiSettings() {
    try {
      const body: Record<string, string> = {};
      if (ai?.ai_base_url !== undefined) body.ai_base_url = ai.ai_base_url;
      if (ai?.ai_model !== undefined) body.ai_model = ai.ai_model;
      if (apiKey.trim()) body.ai_api_key = apiKey.trim();
      const r = await apiOps.saveAiSettings(body);
      setAi(r);
      setApiKey("");
      toast.success("AI 配置已保存（仅测试 Lead 可修改）");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "保存失败");
    }
  }

  async function doGenerate() {
    if (!page) return;
    setBusy(true);
    try {
      const r = await apiOps.aiGenerate(page.id, trace);
      if (r.ok) {
        setAiSteps(r.steps);
        toast.success(`AI 生成了 ${r.steps.length} 条步骤`);
      } else {
        toast.error(r.error ?? "AI 生成失败");
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "AI 请求失败");
    } finally {
      setBusy(false);
    }
  }

  const canEdit = user?.role === "engineer" || user?.role === "lead";

  return (
    <Modal
      open={Boolean(page)}
      width="w-[980px]"
      title={`高级操作 · ${page?.name ?? ""}`}
      onClose={() => {
        if (sid) void stopRecord(false);
        onClose();
      }}
      footer={
        <span className="text-xs text-mute mr-auto">
          提示：三种方式产出的都是「用例脚本」，会与基线对比一起决定截图结果
        </span>
      }
    >
      <div className="flex items-center gap-2">
        {TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={
              tab === t.key
                ? "px-3 py-1.5 rounded-lg text-xs font-medium bg-primary text-white cursor-pointer"
                : "px-3 py-1.5 rounded-lg text-xs bg-soft border border-line text-sub cursor-pointer"
            }
          >
            {t.label}
          </button>
        ))}
        <span className="text-xs text-mute ml-2">{TABS.find((t) => t.key === tab)?.hint}</span>
      </div>

      {!canEdit && (
        <div className="text-xs text-warn bg-primarysoft rounded-lg px-2 py-1.5">
          当前角色仅可查看，配置用例脚本需测试工程师或测试 Lead
        </div>
      )}

      {/* ---------------- 录制 ---------------- */}
      {tab === "record" && (
        <div className="grid grid-cols-[1fr_300px] gap-4">
          <div className="flex flex-col gap-2">
            {!sid ? (
              <div className="h-64 rounded-xl bg-soft border border-dashed border-line flex flex-col items-center justify-center gap-3">
                <span className="text-sm text-sub">点击开始后，在右侧画面上直接操作即可被录制</span>
                <button className="btn-primary" disabled={!canEdit || busy} onClick={startRecord}>
                  {busy ? "启动中…" : "开始录制"}
                </button>
              </div>
            ) : (
              <>
                <div className="flex items-center justify-between text-xs text-sub">
                  <span className="truncate">当前页：{recUrl}</span>
                  <div className="flex gap-2">
                    <button className="btn-success" onClick={() => stopRecord(true)}>
                      保存并结束
                    </button>
                    <button className="btn-outline" onClick={() => stopRecord(false)}>
                      放弃
                    </button>
                  </div>
                </div>
                <img
                  ref={imgRef}
                  alt="录制画面"
                  onClick={onCanvasClick}
                  className={`w-full rounded-xl border border-line bg-white ${
                    clickMode ? "cursor-crosshair" : "cursor-default"
                  }`}
                  onError={(e) => {
                    (e.target as HTMLImageElement).style.opacity = "0.5";
                  }}
                />
                <div className="flex items-center gap-2 text-xs">
                  <label className="flex items-center gap-1.5 text-sub">
                    <input
                      type="checkbox"
                      checked={clickMode}
                      onChange={(e) => setClickMode(e.target.checked)}
                    />
                    点击画面 = 录制点击
                  </label>
                  <span className="text-mute">不勾选时点击画面不记录</span>
                </div>
              </>
            )}
          </div>

          <div className="flex flex-col gap-2">
            <div className="text-xs font-medium text-fg">已录制步骤（{recSteps.length}）</div>
            <div className="max-h-56 overflow-auto pr-1">
              <StepList steps={recSteps} />
            </div>
            <div className="flex flex-col gap-2 pt-2 border-t border-line">
              <input
                className="input !h-9 font-mono text-xs"
                placeholder="CSS 选择器，如 #chat-textarea"
                value={sel}
                onChange={(e) => setSel(e.target.value)}
              />
              <div className="flex gap-2">
                <input
                  className="input !h-9 flex-1 text-xs"
                  placeholder="输入内容"
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                />
                <button className="btn-primary !h-9 text-xs" disabled={!sid || !sel} onClick={doType}>
                  输入
                </button>
              </div>
              <div className="flex gap-2">
                <input
                  className="input !h-9 flex-1 font-mono text-xs"
                  placeholder="按键，如 Enter / ArrowDown"
                  value={keyName}
                  onChange={(e) => setKeyName(e.target.value)}
                />
                <button className="btn-outline !h-9 text-xs" disabled={!sid} onClick={doKey}>
                  按键
                </button>
              </div>
              <span className="text-[11px] text-mute leading-relaxed">
                提示：录制记录的是「选择器 + 动作」，iframe 内的元素暂不支持
              </span>
            </div>
          </div>
        </div>
      )}

      {/* ---------------- 手写 + 调试 ---------------- */}
      {tab === "script" && (
        <div className="grid grid-cols-2 gap-4">
          <div className="flex flex-col gap-2">
            <div className="text-xs font-medium text-fg">Playwright 脚本（page 对象已注入）</div>
            <textarea
              className="input h-64 font-mono text-xs !h-64 resize-none leading-relaxed"
              placeholder={'page.click("#login")\npage.fill("#user", "admin")\npage.press("#user", "Enter")\nprint("已提交登录")'}
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
            <div className="flex gap-2 flex-wrap">
              <button className="btn-primary" disabled={!canEdit || busy} onClick={doDebug}>
                {busy ? "调试中…" : "调试执行"}
              </button>
              <button className="btn-success" disabled={!canEdit} onClick={saveScript}>
                保存脚本
              </button>
              <button className="btn-outline" onClick={doParse}>
                解析为步骤
              </button>
            </div>
            <div className="text-[11px] text-mute leading-relaxed">
              脚本在每次截图前执行（与步骤串联）。安全提示：禁止 import / 文件 / 网络操作，仅供内部测试人员使用。
            </div>
          </div>

          <div className="flex flex-col gap-2">
            {dbg ? (
              <>
                <div
                  className={`text-xs font-medium ${dbg.ok ? "text-ok" : "text-bad"}`}
                >
                  {dbg.ok ? "✓ 调试通过" : "✗ 调试失败"}
                </div>
                {dbg.error && (
                  <pre className="text-[11px] text-bad bg-soft rounded-lg p-2 whitespace-pre-wrap max-h-24 overflow-auto">
                    {dbg.error}
                  </pre>
                )}
                {dbg.log && (
                  <pre className="text-[11px] text-sub bg-soft rounded-lg p-2 whitespace-pre-wrap max-h-24 overflow-auto">
                    {dbg.log}
                  </pre>
                )}
                {dbg.screenshot && (
                  <img src={dbg.screenshot} alt="调试截图" className="rounded-lg border border-line" />
                )}
              </>
            ) : (
              <div className="text-xs text-mute">点「调试执行」查看运行结果与截图</div>
            )}

            {parseResult && (
              <div className="flex flex-col gap-2 pt-2 border-t border-line">
                <div className="text-xs font-medium text-fg">
                  解析结果（{parseResult.steps.length} 步）
                </div>
                {parseResult.warnings.length > 0 && (
                  <div className="text-[11px] text-warn bg-primarysoft rounded-lg p-2 max-h-20 overflow-auto">
                    {parseResult.warnings.map((w, i) => (
                      <div key={i}>· {w}</div>
                    ))}
                  </div>
                )}
                <StepList steps={parseResult.steps} />
                <button
                  className="btn-primary"
                  disabled={!canEdit || parseResult.steps.length === 0}
                  onClick={() => applySteps(parseResult.steps, "解析")}
                >
                  用这些步骤覆盖页面步骤
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ---------------- AI 生成 ---------------- */}
      {tab === "ai" && (
        <div className="grid grid-cols-2 gap-4">
          <div className="flex flex-col gap-2">
            <div className="text-xs font-medium text-fg">AI 接口配置（OpenAI 兼容）</div>
            <input
              className="input !h-9 text-xs"
              placeholder="API 地址，如 https://api.example.com/v1"
              value={ai?.ai_base_url ?? ""}
              onChange={(e) => setAi({ ...(ai as AiSettings), ai_base_url: e.target.value })}
            />
            <input
              className="input !h-9 text-xs"
              placeholder={`模型名${ai?.ai_has_key ? `（当前 key：${ai.ai_key_hint}）` : ""}`}
              value={ai?.ai_model ?? ""}
              onChange={(e) => setAi({ ...(ai as AiSettings), ai_model: e.target.value })}
            />
            <input
              className="input !h-9 text-xs"
              placeholder={ai?.ai_has_key ? "已配置 key，留空表示不修改" : "API Key"}
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
            />
            <button
              className="btn-primary"
              disabled={user?.role !== "lead"}
              onClick={saveAiSettings}
            >
              {user?.role === "lead" ? "保存 AI 配置" : "仅测试 Lead 可修改"}
            </button>
            <div className="text-[11px] text-mute">密钥仅保存在服务端，页面只回显掩码</div>

            <div className="text-xs font-medium text-fg pt-2">描述你的操作</div>
            <textarea
              className="input !h-24 text-xs resize-none"
              placeholder="例如：先在搜索框输入「视觉回归」，然后按回车进入结果页，再点击第一个结果"
              value={trace}
              onChange={(e) => setTrace(e.target.value)}
            />
            <button className="btn-primary" disabled={busy} onClick={doGenerate}>
              {busy ? "生成中…" : "AI 生成步骤"}
            </button>
          </div>

          <div className="flex flex-col gap-2">
            <div className="text-xs font-medium text-fg">生成结果</div>
            {aiSteps ? (
              <>
                <StepList steps={aiSteps} />
                <button
                  className="btn-primary"
                  disabled={!canEdit || aiSteps.length === 0}
                  onClick={() => applySteps(aiSteps, "AI 生成")}
                >
                  应用到该用例
                </button>
              </>
            ) : (
              <div className="text-xs text-mute">
                未配置 API Key 时会提示如何配置；也可先在「录制」页签操作后把轨迹复制过来
              </div>
            )}
          </div>
        </div>
      )}
    </Modal>
  );
}
