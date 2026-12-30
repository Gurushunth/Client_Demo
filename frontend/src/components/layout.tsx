import { useQueryClient } from "@tanstack/react-query";
import { FileDown, LayoutDashboard, LogOut, type LucideIcon, Mail, Menu, Moon, ScrollText, ShieldCheck, Sun, Upload, Users, UsersRound, X } from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router";
import { api } from "@/lib/api";
import { replaceSession, useCurrentUser } from "@/lib/session";
import type { User } from "@/lib/types";
import { cn } from "@/lib/utils";

type Item = { to: string; label: string; icon: LucideIcon; show?: (user: User) => boolean };

const ITEMS: Item[] = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/people", label: "People", icon: Users },
  { to: "/email", label: "E-mail", icon: Mail, show: (user) => user.can_email },
  { to: "/duplicates", label: "Duplicates", icon: UsersRound, show: (user) => user.is_admin },
  { to: "/import", label: "Import", icon: Upload, show: (user) => user.is_admin },
  { to: "/exports", label: "Export log", icon: FileDown },
  { to: "/audit", label: "Audit log", icon: ScrollText, show: (user) => user.is_admin },
  { to: "/admin", label: "Admin", icon: ShieldCheck, show: (user) => user.is_admin },
];

function useTheme() {
  const [dark, setDark] = useState(() => localStorage.getItem("theme") === "dark");
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("theme", dark ? "dark" : "light");
  }, [dark]);
  return [dark, () => setDark(!dark)] as const;
}

export function Layout() {
  const user = useCurrentUser();
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [dark, toggleTheme] = useTheme();
  const { pathname } = useLocation();
  // Close the mobile menu after every navigation.
  useEffect(() => setOpen(false), [pathname]);

  async function signOut() {
    await api.post("/auth/logout").catch(() => undefined);
    replaceSession(client, null);
  }

  const railButton = "flex items-center gap-3 rounded-md px-3 py-2 text-left hover:bg-rail-active hover:text-white";
  return (
    <div className="min-h-dvh lg:pl-56">
      <div className="sticky top-0 z-30 flex h-13 items-center gap-3 bg-rail px-4 text-white lg:hidden">
        <button type="button" onClick={() => setOpen(true)} aria-label="Open menu"><Menu className="size-5" /></button>
        <span className="font-semibold">People Data Portal</span>
      </div>
      {open && <div className="fixed inset-0 z-30 bg-black/50 lg:hidden" onClick={() => setOpen(false)} aria-hidden />}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-56 flex-col bg-rail text-rail-foreground transition-transform lg:visible lg:translate-x-0",
          open ? "translate-x-0" : "invisible -translate-x-full",
        )}
      >
        <div className="flex items-center gap-2.5 px-4 pt-5 pb-6 text-white">
          <img src="/icon.svg" alt="" className="size-8 rounded-md ring-1 ring-white/20" />
          <span className="leading-tight font-semibold">People Data<br />Portal</span>
          <button type="button" className="ml-auto lg:hidden" onClick={() => setOpen(false)} aria-label="Close menu">
            <X className="size-5" />
          </button>
        </div>
        <nav className="grid gap-0.5 px-2">
          {ITEMS.filter((item) => item.show?.(user) ?? true).map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to} to={to} end={to === "/"}
              className={({ isActive }) => cn(railButton, isActive && "bg-rail-active font-medium text-white")}
            >
              <Icon className="size-4" aria-hidden />{label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto grid gap-0.5 px-2 pb-3">
          <button type="button" className={railButton} onClick={toggleTheme}>
            {dark ? <Sun className="size-4" /> : <Moon className="size-4" />}{dark ? "Light mode" : "Dark mode"}
          </button>
          <button type="button" className={railButton} onClick={signOut}><LogOut className="size-4" />Sign out</button>
          <div className="mt-2 border-t border-white/10 px-3 pt-3">
            <p className="truncate font-medium text-white">{user.role_label}</p>
            <p className="line-clamp-2 text-xs">
              {user.department ? `${user.department}, ` : ""}{user.organization ?? "Whole district"}
            </p>
          </div>
        </div>
      </aside>
      <main className="mx-auto max-w-[1500px] px-4 py-6 sm:px-6"><Outlet /></main>
    </div>
  );
}
