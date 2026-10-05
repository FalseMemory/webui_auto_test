import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { useToast } from "../ui";

export default function Login() {
  const { login } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [username, setUsername] = useState("li_test");
  const [password, setPassword] = useState("test123");
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    try {
      await login(username.trim(), password);
      toast.success("登录成功");
      navigate("/", { replace: true });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "登录失败");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="h-screen w-full bg-soft flex items-center justify-center">
      <form
        onSubmit={onSubmit}
        className="w-[440px] bg-surface rounded-2xl border border-line px-10 py-10 flex flex-col gap-5 shadow-[0_8px_24px_-4px_rgba(23,33,61,0.08)]"
      >
        <div className="flex items-center gap-3">
          <svg width="40" height="40" viewBox="0 0 32 32" fill="none">
            <rect x="2" y="6" width="28" height="20" rx="4" fill="var(--c-primary)" />
            <circle cx="16" cy="16" r="6" fill="var(--c-bg)" />
            <circle cx="16" cy="16" r="3" fill="var(--c-primary)" />
          </svg>
          <span className="text-xl font-bold text-fg">视觉回归测试平台</span>
        </div>
        <p className="text-[13px] text-mid">
          自动化视觉差异检测 · 告别人工逐屏比对
        </p>
        <label className="text-[13px] font-medium text-sub -mb-3">用户名</label>
        <input
          className="input font-mono"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          placeholder="li_test / zhang_dev / zhao_lead"
        />
        <label className="text-[13px] font-medium text-sub -mb-3">密码</label>
        <input
          className="input font-mono"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="请输入密码"
        />
        <button className="btn-primary h-11 w-full justify-center text-sm" disabled={loading}>
          {loading ? "登录中…" : "登 录"}
        </button>
        <div className="rounded-lg border border-line bg-soft p-3 flex flex-col gap-2">
          <span className="text-xs text-mid">演示账号（点击自动填充）：</span>
          {(
            [
              { u: "li_test", p: "test123", label: "王工 · 测试工程师" },
              { u: "zhang_dev", p: "dev123", label: "张工 · 前端开发" },
              { u: "zhao_lead", p: "lead123", label: "赵工 · 测试 Lead" },
            ] as const
          ).map((a) => (
            <button
              key={a.u}
              type="button"
              className="flex items-center justify-between text-xs px-2 py-1.5 rounded-md hover:bg-primarysoft cursor-pointer"
              onClick={() => {
                setUsername(a.u);
                setPassword(a.p);
              }}
            >
              <span className="text-sub">{a.label}</span>
              <span className="font-mono text-primary">
                {a.u} / {a.p}
              </span>
            </button>
          ))}
        </div>
        <p className="text-xs text-mute text-center">
          角色权限：测试工程师 · 前端开发 · 测试 Lead
        </p>
      </form>
    </div>
  );
}
