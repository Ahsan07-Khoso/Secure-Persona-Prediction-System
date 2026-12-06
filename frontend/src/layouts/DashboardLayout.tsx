/**
 * Authenticated shell, following the prototype: dark gradient sidebar (collapsible) and a floating
 * top bar with sidebar toggle, page search, alerts bell, theme toggle, user chip and Logout.
 */
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { ChatWidget } from "../components/assistant/ChatWidget";
import { Bell, Moon, PanelLeftClose, PanelLeftOpen, Search, ShieldAlert, ShieldCheck, Sun, UserCircle2, X } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { usePreferences } from "../context/PreferencesContext";
import { useToast } from "../context/ToastContext";
import { alertApi } from "../api/alertApi";
import { onPolicyBlock } from "../api/client";
import { organizationApi } from "../api/organizationApi";
import { cn } from "../utils/cn";
import { fullName } from "../utils/format";
import { navFor, type NavItem } from "./navigation";

interface Brand { name: string; color: string; logo: string }

function Sidebar({ items, title, brand, collapsed, onNavigate }: {
  items: NavItem[]; title: string; brand: Brand | null; collapsed: boolean; onNavigate?: () => void;
}) {
  return (
    <nav aria-label="Main" className="flex h-full flex-col px-[18px] py-6">
      <div className={cn("mb-6 flex items-center gap-2.5 text-white", collapsed && "justify-center")}>
        {brand?.logo
          ? <img src={brand.logo} alt="" className="h-8 w-8 shrink-0 rounded-lg bg-white object-contain p-0.5" />
          : <ShieldCheck className="h-7 w-7 shrink-0" style={{ color: brand?.color ?? "#60a5fa" }} aria-hidden />}
        {!collapsed && (
          <div className="min-w-0">
            <span className="block text-2xl font-bold leading-tight text-slate-50">{title}</span>
            {brand && <span className="block truncate text-xs font-semibold text-slate-300" title={brand.name}>{brand.name}</span>}
          </div>
        )}
      </div>
      <ul className="flex flex-col gap-2.5 overflow-y-auto">
        {items.map(({ to, label, icon: Icon, end }, i) => (
          <li key={to} className="animate-slide-in" style={{ animationDelay: `${i * 50}ms` }}>
            <NavLink
              to={to}
              end={end ?? to === "/dashboard"}
              onClick={onNavigate}
              title={collapsed ? label : undefined}
              className={({ isActive }: { isActive: boolean }) =>
                cn(
                  "flex items-center gap-3 rounded-xl px-3.5 py-[13px] font-medium transition duration-300",
                  collapsed && "justify-center px-0",
                  isActive ? "gradient-active text-white shadow-glow" : "text-sidebar-text hover:gradient-active hover:text-white hover:shadow-glow",
                )
              }
            >
              <Icon className="h-5 w-5 shrink-0" aria-hidden />
              {!collapsed && <span className="truncate">{label}</span>}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}

function PageSearch({ items }: { items: NavItem[] }) {
  const navigate = useNavigate();
  const toast = useToast();
  const [query, setQuery] = useState("");

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    const q = query.trim().toLowerCase();
    if (!q) return;
    const match = items.find((i) => i.label.toLowerCase().includes(q));
    if (match) {
      navigate(match.to);
      setQuery("");
    } else {
      toast.error(`No page matches “${query.trim()}”.`);
    }
  };

  return (
    <form onSubmit={onSubmit} role="search" className="hidden items-center gap-2 rounded-xl border border-line bg-subtle px-3 py-2.5 md:flex">
      <Search className="h-[18px] w-[18px] text-ink-muted" aria-hidden />
      <input
        type="search"
        list="page-search-options"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Search pages..."
        aria-label="Search pages"
        className="w-40 border-none bg-transparent text-sm text-ink outline-none placeholder:text-ink-muted"
      />
      <datalist id="page-search-options">
        {items.map((i) => <option key={i.to} value={i.label} />)}
      </datalist>
    </form>
  );
}

const ICON_BTN = "relative rounded-xl bg-brand-light p-2.5 text-brand lift dark:bg-blue-500/15 dark:text-blue-300";

export function DashboardLayout() {
  const { user, isAdmin, logout } = useAuth();
  const { theme, toggleTheme, sidebarCollapsed, toggleSidebar } = usePreferences();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [openAlerts, setOpenAlerts] = useState<number | null>(null);

  const items = navFor(user);
  const panelTitle = isAdmin ? "Admin Panel" : "User Panel";
  const [brand, setBrand] = useState<Brand | null>(null);
  const lastPolicyToast = useRef(0);

  useEffect(() => setDrawerOpen(false), [location.pathname]);

  // Company branding (name, colour, logo) for the sidebar.
  useEffect(() => {
    const org = user?.organization;
    if (!org) { setBrand(null); return; }
    setBrand({ name: org.name, color: org.primary_color, logo: "" });
    let active = true;
    organizationApi.current()
      .then((o) => active && setBrand({ name: o.name, color: o.primary_color, logo: o.logo }))
      .catch(() => undefined);
    return () => { active = false; };
  }, [user?.organization?.id, user?.organization?.name, user?.organization?.primary_color]);

  // Organisation policy answers from any API call: required 2FA -> Settings; suspended -> sign out.
  useEffect(() => {
    onPolicyBlock((code) => {
      if (code === "ORGANIZATION_SUSPENDED") {
        toast.error("Your organisation's access is suspended. Contact your administrator.");
        void logout().finally(() => navigate("/login", { replace: true }));
        return;
      }
      if (Date.now() - lastPolicyToast.current > 4000) {
        lastPolicyToast.current = Date.now();
        toast.error("Your organisation requires two-factor authentication. Turn it on to continue.");
      }
      if (!window.location.pathname.startsWith("/settings")) navigate("/settings?setup2fa=1");
    });
    return () => onPolicyBlock(null);
  }, [logout, navigate, toast]);

  const mfaRequired = Boolean(user?.organization?.require_mfa && !user?.mfa_enabled);

  // Bell badge: unresolved alerts, refreshed on navigation.
  useEffect(() => {
    let active = true;
    alertApi
      .stats()
      .then((s) => active && setOpenAlerts(Object.values(s.open_by_severity).reduce((a, b) => a + b, 0)))
      .catch(() => active && setOpenAlerts(null));
    return () => { active = false; };
  }, [location.pathname]);

  const handleLogout = async () => {
    setSigningOut(true);
    try {
      await logout();
      toast.success("Signed out.");
    } catch {
      toast.error("Sign-out didn't reach the server, but you've been signed out on this device.");
    } finally {
      navigate("/", { replace: true });
    }
  };

  // The toggle collapses the sidebar on desktop and opens the drawer on smaller screens.
  const onToggle = () => (window.matchMedia("(min-width: 1024px)").matches ? toggleSidebar() : setDrawerOpen(true));

  return (
    <div className="flex min-h-screen bg-canvas">
      <aside className={cn("gradient-sidebar sticky top-0 hidden h-screen shrink-0 shadow-sidebar transition-[width] duration-300 lg:block",
        sidebarCollapsed ? "w-[90px]" : "w-[260px]")}>
        <Sidebar items={items} title={panelTitle} brand={brand} collapsed={sidebarCollapsed} />
      </aside>

      {drawerOpen && (
        <div className="fixed inset-0 z-30 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <div className="absolute inset-0 bg-slate-900/50 backdrop-blur-sm animate-fade-in" onClick={() => setDrawerOpen(false)} />
          <div className="gradient-sidebar absolute inset-y-0 left-0 w-[260px] shadow-sidebar animate-slide-in">
            <button type="button" onClick={() => setDrawerOpen(false)} className="absolute right-3 top-6 rounded-lg p-1.5 text-slate-300 hover:bg-white/10" aria-label="Close navigation">
              <X className="h-5 w-5" aria-hidden />
            </button>
            <Sidebar items={items} title={panelTitle} brand={brand} collapsed={false} onNavigate={() => setDrawerOpen(false)} />
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col p-3 sm:p-[22px]">
        <header className="sticky top-3 z-20 mb-[22px] flex flex-wrap items-center justify-between gap-4 rounded-panel bg-surface/90 px-5 py-[18px] shadow-topbar backdrop-blur-md animate-fade-up sm:top-[22px]">
          <div className="flex items-center gap-3">
            <button type="button" className={ICON_BTN} onClick={onToggle} aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}>
              {sidebarCollapsed ? <PanelLeftOpen className="h-[18px] w-[18px]" aria-hidden /> : <PanelLeftClose className="h-[18px] w-[18px]" aria-hidden />}
            </button>
            <div>
              <h3 className="text-lg font-bold leading-tight sm:text-[22px]">{brand ? `${brand.name} · Secure Persona` : "Secure Persona Dashboard"}</h3>
              <p className="text-sm text-ink-muted">Welcome back, {user ? fullName(user) : ""}</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <PageSearch items={items} />
            <button type="button" className={ICON_BTN} onClick={() => navigate("/alerts?status=NEW")}
              aria-label={openAlerts ? `${openAlerts} unresolved alerts` : "Alerts"}>
              <Bell className="h-[18px] w-[18px]" aria-hidden />
              {openAlerts ? (
                <span className="absolute -right-1.5 -top-1.5 min-w-[20px] rounded-full bg-red-600 px-1.5 text-center text-[11px] font-bold leading-5 text-white">
                  {openAlerts > 99 ? "99+" : openAlerts}
                </span>
              ) : null}
            </button>
            <button type="button" className={ICON_BTN} onClick={toggleTheme} aria-label={theme === "light" ? "Switch to dark mode" : "Switch to light mode"}>
              {theme === "light" ? <Moon className="h-[18px] w-[18px]" aria-hidden /> : <Sun className="h-[18px] w-[18px]" aria-hidden />}
            </button>
            {user && (
              <div className="hidden items-center gap-1.5 rounded-xl bg-subtle px-3.5 py-2.5 font-semibold sm:flex">
                <UserCircle2 className="h-[22px] w-[22px]" aria-hidden />
                <span>{user.first_name || user.username}</span>
              </div>
            )}
            <button type="button" onClick={handleLogout} disabled={signingOut}
              className="gradient-danger rounded-xl px-4 py-2.5 font-semibold text-white lift disabled:opacity-60">
              Logout
            </button>
          </div>
        </header>

        {mfaRequired && (
          <div role="alert" className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200">
            <span className="flex items-center gap-2 font-medium"><ShieldAlert className="h-4 w-4 shrink-0" aria-hidden />
              {brand?.name ?? "Your organisation"} requires two-factor authentication. The rest of the app is locked until you turn it on.</span>
            <Link to="/settings?setup2fa=1" className="rounded-lg bg-amber-600 px-3 py-1.5 font-semibold text-white hover:bg-amber-700">Turn on 2FA</Link>
          </div>
        )}
        <main className="w-full flex-1">
          <Outlet />
        </main>
      </div>
      <ChatWidget />
    </div>
  );
}
