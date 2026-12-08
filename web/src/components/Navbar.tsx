"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Bookmark, Globe, Layers, ShieldCheck, Terminal, Wand2 } from "lucide-react";
import { useMoodboard } from "@/lib/moodboard-store";
import { useLocale } from "@/lib/i18n";
import { GitHubButtons } from "@/components/GitHubButtons";

export function Navbar() {
  const pathname = usePathname();
  const { totalUniqueSaved, hydrated } = useMoodboard();
  const { locale, setLocale } = useLocale();
  const isEn = locale === "en";

  const navItems = [
    { href: "/", label: isEn ? "Gallery" : "画廊", shortLabel: isEn ? "Gallery" : "画廊", icon: Layers },
    {
      href: "/studio",
      label: isEn ? "AI Studio" : "AI 作图工坊",
      shortLabel: isEn ? "Studio" : "作图",
      icon: Wand2,
      highlight: true,
    },
    {
      href: "/moodboard",
      label: isEn ? "Moodboard" : "灵感板",
      shortLabel: "",
      icon: Bookmark,
      badge: hydrated ? totalUniqueSaved : undefined,
    },
    { href: "/guide", label: isEn ? "CLI Guide" : "入库工具", shortLabel: "", icon: Terminal },
    { href: "/copyright", label: isEn ? "Copyright" : "版权说明", shortLabel: "", icon: ShieldCheck },
  ];

  return (
    <header className="sticky top-0 z-40 bg-[#f4f3ef]/80 backdrop-blur-2xl border-b border-white/85 shadow-[0_12px_30px_-20px_rgba(34,32,28,0.14)]">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-transparent via-stone-400/35 to-transparent"
      />
      <div className="w-full max-w-[1920px] mx-auto px-3 sm:px-5 lg:px-6 h-15 py-2.5 flex items-center justify-between gap-3">
        <Link href="/" className="flex items-center gap-2.5 group shrink-0">
          <div className="relative w-8 h-8 rounded-xl bg-gradient-to-b from-[#44464b] to-[#2b2d31] flex items-center justify-center text-[#faf9f6] font-extrabold text-xs shadow-[0_8px_18px_-6px_rgba(34,32,28,0.38),inset_0_1px_0_rgba(255,255,255,0.28)] group-hover:scale-105 group-hover:-rotate-3 transition-all duration-200 shrink-0">
            SF
          </div>
          <span className="font-extrabold text-[#262729] tracking-tight text-base sm:text-[17px] whitespace-nowrap">
            {isEn ? "SciFig Gallery" : "SciFig 科研画廊"}
          </span>
        </Link>

        <div className="flex items-center gap-2 sm:gap-3 shrink-0">
          <nav className="inline-flex items-center gap-1 p-1 rounded-2xl bg-[#e5e3dd]/85 border border-white/85 shadow-[inset_0_2px_5px_rgba(34,32,28,0.07)] backdrop-blur-md shrink-0">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-xl text-xs sm:text-[13px] font-semibold whitespace-nowrap shrink-0 transition-all duration-200 ${
                    active
                      ? "bg-gradient-to-b from-white to-[#f4f6fa] text-[#1e2430] shadow-[0_6px_14px_-6px_rgba(15,23,42,0.22),inset_0_1px_0_rgba(255,255,255,1)] -translate-y-[0.5px]"
                      : "text-slate-600 hover:text-slate-900 hover:bg-white/60"
                  }`}
                >
                  <Icon className={`w-3.5 h-3.5 shrink-0 ${active ? "text-slate-800" : "text-slate-500"}`} />
                  <span className="hidden md:inline whitespace-nowrap">{item.label}</span>
                  {item.shortLabel ? (
                    <span className="md:hidden whitespace-nowrap">{item.shortLabel}</span>
                  ) : null}
                  {typeof item.badge === "number" && item.badge > 0 && (
                    <span
                      className={`ml-0.5 px-1.5 py-0.5 rounded-full text-[10px] leading-none font-bold shrink-0 ${
                        active
                          ? "bg-[#2c3442] text-white"
                          : "bg-slate-300/75 text-slate-700"
                      }`}
                    >
                      {item.badge}
                    </span>
                  )}
                </Link>
              );
            })}
          </nav>

          <GitHubButtons />

          {/* Segmented Chinese / English Language Switcher */}
          <div
            role="group"
            aria-label="Language Switcher"
            className="inline-flex items-center p-1 rounded-2xl bg-[#dfe4ec]/80 border border-white/85 shadow-[inset_0_2px_5px_rgba(15,23,42,0.08)] text-xs font-semibold shrink-0"
          >
            <Globe className="w-3.5 h-3.5 text-slate-500 ml-1.5 mr-1 hidden sm:inline" />
            <button
              type="button"
              onClick={() => setLocale("zh")}
              className={`px-2 py-1 rounded-xl transition-all ${
                !isEn
                  ? "bg-[#2c3442] text-white shadow-sm"
                  : "text-slate-500 hover:text-slate-900"
              }`}
            >
              中
            </button>
            <button
              type="button"
              onClick={() => setLocale("en")}
              className={`px-2 py-1 rounded-xl transition-all ${
                isEn
                  ? "bg-[#2c3442] text-white shadow-sm"
                  : "text-slate-500 hover:text-slate-900"
              }`}
            >
              EN
            </button>
          </div>
        </div>
      </div>
    </header>
  );
}
