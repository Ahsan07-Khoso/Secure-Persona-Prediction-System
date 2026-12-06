import {
  Activity, BellRing, BrainCircuit, Building2, FileLock2, FolderLock, Globe2, History, Inbox, KeyRound, LayoutDashboard,
  ListChecks, Radar, Settings, ShieldAlert, ShieldHalf, Users,
} from "lucide-react";
import type { User } from "../types/models";

export interface NavItem { to: string; label: string; icon: typeof LayoutDashboard; end?: boolean }

/** Menus follow the prototype's separate Admin Panel / User Panel sidebars. */
export const USER_NAV: NavItem[] = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/predict", label: "My Prediction", icon: BrainCircuit },
  { to: "/persona", label: "My Persona", icon: KeyRound },
  { to: "/predictions", label: "Prediction History", icon: History },
  { to: "/files", label: "My Files", icon: FolderLock },
  { to: "/shared", label: "Shared With Me", icon: Inbox },
  { to: "/alerts", label: "My Alerts", icon: BellRing },
  { to: "/activity", label: "My Activity", icon: Activity },
  { to: "/settings", label: "Settings", icon: Settings },
];

export const ADMIN_NAV: NavItem[] = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/admin/users", label: "Users", icon: Users },
  { to: "/predictions", label: "Predictions", icon: History },
  { to: "/predict", label: "Predict Persona", icon: BrainCircuit },
  { to: "/alerts", label: "Alerts", icon: BellRing },
  { to: "/activity", label: "Activity Logs", icon: Activity },
  { to: "/admin/security-events", label: "Security Events", icon: Radar },
  { to: "/admin/rules", label: "Detection Rules", icon: ListChecks },
  { to: "/admin/risk", label: "Risk & Reports", icon: ShieldAlert },
  { to: "/files", label: "Protected Files", icon: FolderLock },
  { to: "/shared", label: "File Sharing", icon: Inbox },
  { to: "/admin/models", label: "Persona Models", icon: FileLock2 },
  { to: "/admin", label: "System Overview", icon: ShieldHalf, end: true },
  { to: "/settings", label: "Settings", icon: Settings },
];

const ORGANIZATION_ITEM: NavItem = { to: "/admin/organization", label: "Organization", icon: Building2 };
const PLATFORM_ITEM: NavItem = { to: "/platform", label: "Platform (all companies)", icon: Globe2 };

/** The menu for this account: admins of a company also manage it; platform operators manage every company. */
export function navFor(user: User | null): NavItem[] {
  if (!user || user.role !== "ADMIN") return USER_NAV;
  const items = [...ADMIN_NAV];
  const settingsIndex = items.findIndex((i) => i.to === "/settings");
  if (user.organization) items.splice(settingsIndex, 0, ORGANIZATION_ITEM);
  if (user.is_platform_admin) items.splice(items.findIndex((i) => i.to === "/settings"), 0, PLATFORM_ITEM);
  return items;
}
