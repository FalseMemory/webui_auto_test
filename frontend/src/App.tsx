import { Navigate, NavLink, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "./auth";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import CaseManage from "./pages/CaseManage";
import CaseWorkspace from "./pages/CaseWorkspace";
import CaseFormPage from "./pages/CaseFormPage";
import DiffReview from "./pages/DiffReview";
import Defects from "./pages/Defects";
import Report from "./pages/Report";
import Stats from "./pages/Stats";
import { useEffect, useState } from "react";

const NAV = [
  { to: "/", label: "测试看板", icon: IconDashboard, end: true },
  { to: "/cases", label: "用例管理", icon: IconPages },
  { to: "/diff", label: "对比与审核", icon: IconDiff },
  { to: "/reports", label: "测试报告", icon: IconReport },
  { to: "/defects", label: "缺陷管理", icon: IconDefect },
  { to: "/stats", label: "统计导出", icon: IconStats },
];

function IconDashboard({ active }: { active: boolean }) {
  const c = active ? "var(--c-primary)" : "var(--c-mid)";
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
      <rect x="3" y="3" width="6" height="6" rx="1" stroke={c} strokeWidth="1.5" />
      <rect x="11" y="3" width="6" height="6" rx="1" stroke={c} strokeWidth="1.5" />
      <rect x="3" y="11" width="6" height="6" rx="1" stroke={c} strokeWidth="1.5" />
      <rect x="11" y="11" width="6" height="6" rx="1" stroke={c} strokeWidth="1.5" />
    </svg>
  );
}
function IconPages({ active }: { active: boolean }) {
  const c = active ? "var(--c-primary)" : "var(--c-mid)";
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
      <rect x="3" y="4" width="14" height="12" rx="2" stroke={c} strokeWidth="1.5" />
      <path d="M3 8H17" stroke={c} strokeWidth="1.5" />
    </svg>
  );
}
function IconDiff({ active }: { active: boolean }) {
  const c = active ? "var(--c-primary)" : "var(--c-mid)";
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
      <rect x="3" y="3" width="10" height="10" rx="1" stroke={c} strokeWidth="1.5" />
      <rect x="7" y="7" width="10" height="10" rx="1" stroke={c} strokeWidth="1.5" />
    </svg>
  );
}
function IconReport({ active }: { active: boolean }) {
  const c = active ? "var(--c-primary)" : "var(--c-mid)";
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
      <rect x="4" y="3" width="12" height="14" rx="2" stroke={c} strokeWidth="1.5" />
      <path d="M7 7H13M7 10H13M7 13H11" stroke={c} strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}
function IconDefect({ active }: { active: boolean }) {
  const c = active ? "var(--c-primary)" : "var(--c-mid)";
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
      <ellipse cx="10" cy="11" rx="5" ry="6" stroke={c} strokeWidth="1.5" />
      <path
        d="M10 5V2M5 8L2.5 6M15 8L17.5 6M5 14L2.5 16M15 14L17.5 16"
        stroke={c}
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}
function IconStats({ active }: { active: boolean }) {
  const c = active ? "var(--c-primary)" : "var(--c-mid)";
  return (
    <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
      <path d="M5 16V10M10 16V6M15 16V12" stroke={c} strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

const PAGE_TITLES: Record<string, string> = {
  "/": "测试看板",
  "/cases": "用例管理",
  "/cases/new": "新增用例",
  "/diff": "对比与审核",
  "/reports": "测试报告",
  "/defects": "缺陷管理",
  "/stats": "统计导出",
  // 用例工作台/编辑页为动态路由，标题在 Layout 内按前缀匹配
  "/cases/": "用例详情",
  "/cases/:id/edit": "修改用例",
};

/** 动态路由（/cases/:caseId）按最长前缀匹配标题 */
function resolveTitle(pathname: string): string {
  if (PAGE_TITLES[pathname]) return PAGE_TITLES[pathname];
  const hit = Object.keys(PAGE_TITLES)
    .filter((k) => k !== "/" && pathname.startsWith(k))
    .sort((a, b) => b.length - a.length)[0];
  return hit ? PAGE_TITLES[hit] : "测试看板";
}

function Layout() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const [theme, setTheme] = useState(
    document.documentElement.dataset.theme || "dark",
  );
  const title = resolveTitle(location.pathname);
  if (!user) return <Navigate to="/login" replace />;

  function toggleTheme() {
    const next = theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("vrt_theme", next);
    setTheme(next);
  }

  return (
    <div className="flex h-screen w-full bg-soft">
      <aside className="w-60 shrink-0 bg-surface border-r border-line flex flex-col">
        <div className="h-16 px-5 flex items-center gap-3">
          <svg width="32" height="32" viewBox="0 0 32 32" fill="none">
            <rect x="2" y="6" width="28" height="20" rx="4" fill="var(--c-primary)" />
            <circle cx="16" cy="16" r="6" fill="var(--c-bg)" />
            <circle cx="16" cy="16" r="3" fill="var(--c-primary)" />
          </svg>
          <span className="font-bold text-[15px] text-fg">视觉回归测试平台</span>
        </div>
        <nav className="px-3 py-3 flex flex-col gap-1">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-3 rounded-lg text-sm font-medium ${
                  isActive
                    ? "bg-primarysoft text-primary"
                    : "text-sub hover:bg-hover"
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <item.icon active={isActive} />
                  <span>{item.label}</span>
                </>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="flex-1" />
        <div className="px-5 py-5 flex items-center gap-3">
          <svg width="36" height="36" viewBox="0 0 36 36" fill="none">
            <circle cx="18" cy="18" r="18" fill="var(--c-primary-soft)" />
            <circle cx="18" cy="14" r="6" fill="var(--c-primary)" />
            <path d="M6 32C7 26 12 23 18 23C24 23 29 26 30 32" fill="var(--c-primary)" />
          </svg>
          <div className="text-[13px] text-sub">
            {user.displayName} · {user.roleLabel}
          </div>
        </div>
      </aside>
      <main className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-surface border-b border-line px-6 flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2 text-[13px]">
            <span className="text-mid">首页</span>
            <span className="text-mute">/</span>
            <span className="text-fg font-medium">{title}</span>
          </div>          <div className="flex items-center gap-3">
            <button className="btn-outline" onClick={toggleTheme}>
              {theme === "light" ? "🌙 暗色" : "☀️ 明亮"}
            </button>
            <button className="btn-outline" onClick={logout}>
              退出登录
            </button>
          </div>
        </header>
        <div className="flex-1 overflow-auto p-8">
          <Outlet />
        </div>
      </main>
    </div>
  );
}

export default function App() {
  const { user } = useAuth();
  const [booted, setBooted] = useState(false);
  useEffect(() => {
    // 等待 /me 恢复会话，避免闪现登录页
    const t = setTimeout(() => setBooted(true), 200);
    return () => clearTimeout(t);
  }, []);
  if (!booted && user === null && localStorage.getItem("vrt_token")) {
    return <div className="h-screen w-full bg-soft" />;
  }
  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to="/" replace /> : <Login />} />
      <Route element={<Layout />}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/cases" element={<CaseManage />} />
      <Route path="/cases/new" element={<CaseFormPage mode="create" />} />
      <Route path="/cases/:caseId/edit" element={<CaseFormPage mode="edit" />} />
        <Route path="/cases/:caseId" element={<CaseWorkspace />} />
        <Route path="/diff" element={<DiffReview />} />
        <Route path="/reports" element={<Report />} />
        <Route path="/defects" element={<Defects />} />
        <Route path="/stats" element={<Stats />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
