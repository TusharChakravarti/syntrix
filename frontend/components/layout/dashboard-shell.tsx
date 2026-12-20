
"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion } from "motion/react";
import {
  Activity,
  ArrowUpRight,
  Bell,
  ChevronDown,
  CircleHelp,
  Command,
  GitBranch,
  LayoutDashboard,
  Menu,
  Network,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  X,
  Zap,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

type NavItem = {
  label: string;
  href: string;
  icon: LucideIcon;
  description?: string;
};

const primaryNavigation: NavItem[] = [
  { label: "Overview", href: "/overview", icon: LayoutDashboard },
  { label: "Repositories", href: "/repositories", icon: GitBranch },
  { label: "Dependency graph", href: "/graph", icon: Network },
  { label: "Investigations", href: "/investigations", icon: Activity },
];

const intelligenceNavigation: NavItem[] = [
  { label: "Impact analysis", href: "/impact", icon: Zap },
  { label: "AI insights", href: "/insights", icon: Sparkles },
];

function BrandMark() {
  return (
    <div className="relative flex size-9 items-center justify-center rounded-xl border border-blue-400/20 bg-blue-500/10">
      <svg
        viewBox="0 0 32 32"
        className="size-6"
        fill="none"
        aria-hidden="true"
      >
        <path
          d="M7 22.5 16 6l9 16.5H7Z"
          stroke="#83A7FF"
          strokeWidth="1.8"
          strokeLinejoin="round"
        />
        <path
          d="M11.3 22.5 16 14l4.7 8.5"
          stroke="#83A7FF"
          strokeWidth="1.8"
          strokeLinejoin="round"
        />
        <circle cx="16" cy="22.5" r="2" fill="#83A7FF" />
      </svg>
    </div>
  );
}

function SidebarContent({
  onNavigate,
}: {
  onNavigate?: () => void;
}) {
  const pathname = usePathname();

  const renderItems = (items: NavItem[]) =>
    items.map((item) => {
      const active =
        pathname === item.href ||
        (item.href !== "/overview" && pathname.startsWith(item.href));

      const Icon = item.icon;

      return (
        <Link
          key={item.href}
          href={item.href}
          onClick={onNavigate}
          className={`group flex items-center gap-3 rounded-lg px-3 py-2.5 text-[13px] transition-all duration-150 ${
            active
              ? "border border-blue-400/15 bg-blue-500/[0.11] text-blue-200 shadow-[inset_2px_0_0_#78a0ff]"
              : "border border-transparent text-slate-400 hover:bg-white/[0.045] hover:text-slate-100"
          }`}
        >
          <Icon
            size={16}
            strokeWidth={1.8}
            className={
              active
                ? "text-blue-300"
                : "text-slate-500 transition-colors group-hover:text-slate-300"
            }
          />
          <span className="flex-1">{item.label}</span>
          {active && (
            <span className="size-1.5 rounded-full bg-blue-300 shadow-[0_0_8px_#78a0ff]" />
          )}
        </Link>
      );
    });

  return (
    <div className="flex h-full flex-col">
      <div className="flex h-[72px] items-center gap-3 border-b border-white/[0.07] px-5">
        <BrandMark />
        <div className="min-w-0">
          <div className="text-[16px] font-semibold tracking-[-0.04em] text-slate-100">
            syntrix<span className="text-blue-400">.</span>
          </div>
          <div className="mt-0.5 text-[9px] font-medium uppercase tracking-[0.19em] text-slate-500">
            Code intelligence
          </div>
        </div>
      </div>

      <div className="border-b border-white/[0.07] p-3">
        <div className="flex items-center gap-3 rounded-xl border border-white/[0.08] bg-white/[0.025] p-3">
          <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-slate-700/70 text-[11px] font-semibold text-slate-200">
            SW
          </div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-xs font-medium text-slate-200">
              Syntrix workspace
            </div>
            <div className="mt-0.5 text-[10px] text-slate-500">
              Personal workspace
            </div>
          </div>
          <ChevronDown size={14} className="text-slate-500" />
        </div>
      </div>

      <nav className="flex-1 space-y-7 overflow-y-auto px-3 py-6">
        <div>
          <div className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-600">
            Workspace
          </div>
          <div className="space-y-1">{renderItems(primaryNavigation)}</div>
        </div>

        <div>
          <div className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-600">
            Intelligence
          </div>
          <div className="space-y-1">{renderItems(intelligenceNavigation)}</div>
        </div>
      </nav>

      <div className="border-t border-white/[0.07] p-3">
        <div className="mb-3 rounded-xl border border-blue-400/10 bg-blue-500/[0.055] p-3">
          <div className="flex items-center gap-2 text-[11px] font-medium text-slate-300">
            <ShieldCheck size={14} className="text-blue-300" />
            Engineering workspace
          </div>
          <p className="mt-1.5 text-[10px] leading-relaxed text-slate-500">
            Understand your system. Trace every dependency.
          </p>
        </div>
        <div className="space-y-1">
          <div className="flex items-center gap-3 rounded-lg px-3 py-2 text-xs text-slate-500">
            <CircleHelp size={15} />
            Help & documentation
          </div>
          <div className="flex items-center gap-3 rounded-lg px-3 py-2 text-xs text-slate-500">
            <Settings2 size={15} />
            Settings
          </div>
        </div>
        <div className="mt-4 flex items-center justify-between px-3 text-[10px] text-slate-600">
          <span>Syntrix Preview</span>
          <span>v0.1.0</span>
        </div>
      </div>
    </div>
  );
}

export function DashboardShell({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const pathname = usePathname();

  const currentItem = [...primaryNavigation, ...intelligenceNavigation].find(
    (item) => pathname === item.href || pathname.startsWith(`${item.href}/`),
  );

  return (
    <div className="min-h-screen bg-[#090d15] text-slate-100">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[252px] border-r border-white/[0.07] bg-[#0b1019] lg:block">
        <SidebarContent />
      </aside>

      <AnimatePresence>
        {mobileOpen && (
          <>
            <motion.button
              type="button"
              aria-label="Close navigation"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileOpen(false)}
              className="fixed inset-0 z-40 bg-black/65 backdrop-blur-sm lg:hidden"
            />
            <motion.aside
              initial={{ x: -280 }}
              animate={{ x: 0 }}
              exit={{ x: -280 }}
              transition={{ duration: 0.22, ease: "easeOut" }}
              className="fixed inset-y-0 left-0 z-50 w-[270px] border-r border-white/10 bg-[#0b1019] lg:hidden"
            >
              <div className="absolute right-3 top-5 z-10">
                <button
                  type="button"
                  onClick={() => setMobileOpen(false)}
                  aria-label="Close menu"
                  className="rounded-lg p-2 text-slate-400 hover:bg-white/10 hover:text-white"
                >
                  <X size={18} />
                </button>
              </div>
              <SidebarContent onNavigate={() => setMobileOpen(false)} />
            </motion.aside>
          </>
        )}
      </AnimatePresence>

      <div className="lg:pl-[252px]">
        <header className="sticky top-0 z-20 flex h-[64px] items-center justify-between border-b border-white/[0.07] bg-[#090d15]/90 px-4 backdrop-blur-xl sm:px-7">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="rounded-lg p-2 text-slate-400 hover:bg-white/[0.06] hover:text-white lg:hidden"
            >
              <Menu size={19} />
            </button>

            <div className="flex min-w-0 items-center gap-2 text-xs">
              <span className="hidden text-slate-600 sm:inline">Workspace</span>
              <span className="hidden text-slate-700 sm:inline">/</span>
              <span className="truncate font-medium text-slate-200">
                {currentItem?.label ?? "Workspace"}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            <div className="hidden h-9 w-[220px] items-center gap-2 rounded-lg border border-white/[0.08] bg-white/[0.025] px-3 text-slate-500 md:flex">
              <Search size={14} />
              <span className="flex-1 text-[11px]">Search workspace</span>
              <span className="flex items-center gap-0.5 rounded border border-white/10 px-1.5 py-0.5 text-[9px]">
                <Command size={9} /> K
              </span>
            </div>

            <div className="mx-1 hidden h-5 w-px bg-white/10 sm:block" />

            <button
              type="button"
              aria-label="Notifications"
              className="relative rounded-lg p-2 text-slate-500 transition hover:bg-white/[0.06] hover:text-slate-200"
            >
              <Bell size={17} strokeWidth={1.8} />
              <span className="absolute right-2 top-2 size-1.5 rounded-full bg-blue-400" />
            </button>

            <div className="flex size-8 items-center justify-center rounded-full border border-white/10 bg-gradient-to-br from-slate-600 to-slate-800 text-[10px] font-semibold text-slate-100">
              TC
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1600px] px-4 py-7 sm:px-7 sm:py-9 xl:px-10">
          {children}
        </main>

        <footer className="flex flex-col gap-2 border-t border-white/[0.06] px-4 py-5 text-[10px] text-slate-600 sm:flex-row sm:items-center sm:justify-between sm:px-7 xl:px-10">
          <span>© 2026 Syntrix. Codebase intelligence for engineering teams.</span>
          <span className="flex items-center gap-2">
            <span className="size-1.5 rounded-full bg-emerald-400" />
            Workspace interface preview
            <ArrowUpRight size={11} />
          </span>
        </footer>
      </div>
    </div>
  );
}