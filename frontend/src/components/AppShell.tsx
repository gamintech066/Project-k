"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Cpu, Film, Home, SlidersHorizontal } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { ResourceSnapshot } from "@/lib/types";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [resources, setResources] = useState<ResourceSnapshot | null>(null);
  const [apiOnline, setApiOnline] = useState<boolean>(true);

  useEffect(() => {
    let active = true;
    const poll = async () => {
      try {
        const snap = await api.getResources();
        if (active) {
          setResources(snap);
          setApiOnline(true);
        }
      } catch {
        if (active) setApiOnline(false);
      }
    };
    poll();
    const timer = setInterval(poll, 3500);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  const navItems = [
    { href: "/", label: "Home", icon: Home },
    { href: "/studio", label: "Studio", icon: Film },
    { href: "/settings/system", label: "System & Performance", icon: SlidersHorizontal },
  ];

  const pressureBadge =
    resources?.memory_pressure === "critical"
      ? "text-red-300 border-red-400/35 bg-red-500/15"
      : resources?.memory_pressure === "high"
      ? "text-amber-200 border-amber-300/30 bg-amber-400/15"
      : "text-emerald-200 border-emerald-400/30 bg-emerald-500/15";

  const isStudio = pathname.startsWith("/studio");

  return (
    <div
      className={`${
        isStudio ? "h-screen overflow-hidden" : "min-h-screen"
      } flex flex-col text-[#f5f5f7]`}
    >
      <header className="h-12 shrink-0 px-3 pt-2 flex items-center justify-between gap-3">
        <div className="liquid-glass rounded-2xl h-10 w-full px-3.5 flex items-center justify-between">
          <div className="flex items-center gap-4">
            <Link href="/" className="flex items-center gap-2.5 tracking-tight">
              <img
                src="/logo.png"
                alt="Project K"
                className="h-6 w-6 rounded-lg object-cover border border-white/[0.16] shadow-[inset_0_1px_0_rgba(255,255,255,0.2)]"
              />
              <span className="text-[13px] font-semibold text-[#f5f5f7]">Project K</span>
              <span className="text-[10px] font-mono text-[#a1a7b3] bg-white/[0.06] border border-white/[0.09] px-1.5 py-0.5 rounded-full">
                v0.2
              </span>
            </Link>

            <nav className="flex items-center gap-1 bg-white/[0.04] p-0.5 rounded-full border border-white/[0.08]">
              {navItems.map((item) => {
                const Icon = item.icon;
                const isActive =
                  item.href === "/"
                    ? pathname === "/"
                    : pathname.startsWith(item.href);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium transition-all ${
                      isActive
                        ? "bg-white/[0.14] text-[#f5f5f7] shadow-[inset_0_1px_0_rgba(255,255,255,0.22)] border border-white/[0.14]"
                        : "text-[#a1a7b3] hover:text-[#f5f5f7] border border-transparent"
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-2 text-[11px] font-mono">
            {!apiOnline ? (
              <span className="px-2.5 py-0.5 rounded-full border border-red-400/40 bg-red-500/15 text-red-200">
                Backend offline (127.0.0.1:8000)
              </span>
            ) : resources ? (
              <>
                <span className="hidden md:inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-white/[0.05] border border-white/[0.08] text-[#a1a7b3]">
                  <Cpu className="w-3 h-3 text-[#f5b942]" />
                  {resources.cpu_percent.toFixed(0)}%
                </span>
                <span className={`px-2.5 py-0.5 rounded-full border backdrop-blur-md ${pressureBadge}`}>
                  {resources.ram_available_mb} MB free ({resources.memory_pressure})
                </span>
                {resources.active_heavy_jobs > 0 || resources.queued_jobs > 0 ? (
                  <span className="px-2.5 py-0.5 rounded-full border border-amber-300/35 bg-amber-400/15 text-amber-200">
                    Jobs {resources.active_heavy_jobs}/{resources.queued_jobs}
                  </span>
                ) : null}
              </>
            ) : null}
          </div>
        </div>
      </header>

      <main
        className={
          isStudio
            ? "flex-1 min-h-0 flex flex-col overflow-hidden"
            : "flex-1 max-w-6xl w-full mx-auto px-5 py-6"
        }
      >
        {children}
      </main>
    </div>
  );
}
