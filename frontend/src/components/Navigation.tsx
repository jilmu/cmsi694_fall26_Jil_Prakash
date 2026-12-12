"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { MessageSquare, Globe, ClipboardList, Info, Library } from "lucide-react";

// /explore and /profile are Sprint 0 scaffold pages backed by routes that are now off
// (settings.enable_legacy_routes), so they're no longer linked.
const NAV_ITEMS = [
  { href: "/", label: "Home", short: "Home", icon: Globe },
  { href: "/intake", label: "Get Started", short: "Form", icon: ClipboardList },
  { href: "/chat", label: "Assistant", short: "Assistant", icon: MessageSquare },
  { href: "/visas", label: "All Visas", short: "Visas", icon: Library },
  { href: "/about", label: "About", short: "About", icon: Info },
];

export default function Navigation() {
  const pathname = usePathname();

  return (
    <header className="sticky top-0 z-50 bg-white border-b border-slate-200 shadow-sm">
      <div className="max-w-7xl mx-auto px-4">
        <div className="flex items-center justify-between h-16">
          {/* Logo */}
          <Link href="/" className="flex items-center gap-2.5">
            <div className="w-8 h-8 bg-brand-600 rounded-lg flex items-center justify-center">
              <span className="text-white font-bold text-sm">VP</span>
            </div>
            <span className="hidden sm:inline font-bold text-xl text-slate-900">
              Visa<span className="text-brand-600">Path</span>
            </span>
          </Link>

          {/* Nav links */}
          <nav className="flex items-center gap-0.5 sm:gap-1">
            {NAV_ITEMS.map((item) => {
              const isActive =
                item.href === "/"
                  ? pathname === "/"
                  : pathname.startsWith(item.href);

              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-label={item.label}
                  aria-current={isActive ? "page" : undefined}
                  className={`flex flex-col md:flex-row items-center gap-0.5 md:gap-2 px-2 md:px-4 py-1.5 md:py-2 rounded-lg text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-brand-50 text-brand-700"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  <item.icon className="w-4 h-4" />
                  <span className="md:hidden text-[10px] leading-none">{item.short}</span>
                  <span className="hidden md:inline">{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </div>
      </div>
    </header>
  );
}
