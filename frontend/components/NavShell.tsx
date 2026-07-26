"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", label: "Today" },
  { href: "/chief-of-staff", label: "Chief of Staff" },
  { href: "/agents", label: "Agents" },
  { href: "/projects", label: "Projects" },
  { href: "/approvals", label: "Approvals" },
  { href: "/notifications", label: "Notifications" },
  { href: "/activity", label: "Activity" },
  { href: "/memory", label: "Memory" },
  { href: "/connections", label: "Connections" },
  { href: "/settings", label: "Settings" },
];

export function NavShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [theme, setTheme] = useState<"light" | "dark" | null>(() => {
    if (typeof window === "undefined") return null;
    const stored = window.localStorage.getItem("acc-theme");
    return stored === "light" || stored === "dark" ? stored : null;
  });
  const [busy, setBusy] = useState(false);

  // Synchronizes the DOM attribute with theme state (an external system,
  // not a state derivation) — the initial value itself is read lazily in
  // useState above so there's no separate "hydrate from localStorage" effect.
  useEffect(() => {
    if (theme) {
      document.documentElement.setAttribute("data-theme", theme);
    }
  }, [theme]);

  function toggleTheme() {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    window.localStorage.setItem("acc-theme", next);
  }

  async function pauseAllAgents() {
    setBusy(true);
    try {
      // Phase 1: agent scheduling isn't wired to a standalone control yet;
      // pausing notifications is the safe, always-available lever exposed
      // today. See README for the roadmap on a dedicated agent-pause API.
      await api.post("/notifications/pause-all");
      alert("All notifications paused. (Agent scheduling controls are tracked as follow-up work — see README.)");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">
        Skip to content
      </a>
      <nav className="sidebar" aria-label="Main navigation">
        <div className="brand">Command Center</div>
        {NAV_ITEMS.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            className="nav-link"
            aria-current={pathname === item.href ? "page" : undefined}
          >
            {item.label}
          </Link>
        ))}
        <div className="theme-toggle" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <button className="btn" onClick={toggleTheme} aria-label="Toggle light and dark theme">
            {theme === "dark" ? "☀ Light mode" : "☾ Dark mode"}
          </button>
          <button className="btn btn-danger" onClick={pauseAllAgents} disabled={busy}>
            Pause all notifications
          </button>
        </div>
      </nav>
      <main className="main" id="main-content">
        {children}
      </main>
    </div>
  );
}
