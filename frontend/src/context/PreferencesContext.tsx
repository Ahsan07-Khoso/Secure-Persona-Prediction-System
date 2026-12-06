/**
 * UI preferences from the prototype: light/dark theme and a collapsible sidebar.
 * Stored in localStorage because they are harmless display settings (tokens are never stored there).
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

type Theme = "light" | "dark";

interface PreferencesValue {
  theme: Theme;
  toggleTheme: () => void;
  sidebarCollapsed: boolean;
  toggleSidebar: () => void;
}

const PreferencesContext = createContext<PreferencesValue | null>(null);

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* private mode etc. — preference just isn't remembered */
  }
}

export function PreferencesProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(() => (read("spp-theme") === "dark" ? "dark" : "light"));
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => read("spp-sidebar") === "collapsed");

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    write("spp-theme", theme);
  }, [theme]);

  useEffect(() => write("spp-sidebar", sidebarCollapsed ? "collapsed" : "expanded"), [sidebarCollapsed]);

  const toggleTheme = useCallback(() => setTheme((t) => (t === "light" ? "dark" : "light")), []);
  const toggleSidebar = useCallback(() => setSidebarCollapsed((c) => !c), []);

  const value = useMemo(() => ({ theme, toggleTheme, sidebarCollapsed, toggleSidebar }), [theme, toggleTheme, sidebarCollapsed, toggleSidebar]);
  return <PreferencesContext.Provider value={value}>{children}</PreferencesContext.Provider>;
}

export function usePreferences(): PreferencesValue {
  const ctx = useContext(PreferencesContext);
  if (!ctx) throw new Error("usePreferences must be used inside <PreferencesProvider>");
  return ctx;
}
