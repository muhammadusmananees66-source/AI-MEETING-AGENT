"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { OrgUser, clearToken, getCurrentUser, isSignedIn } from "@/lib/api";
import { Icon, Logo, cx, type IconName } from "../components/ui";

const NAV_ITEMS: { href: string; label: string; icon: IconName }[] = [
  { href: "/meetings", label: "Meetings", icon: "mic" },
  { href: "/chat", label: "Ask across meetings", icon: "sparkles" },
  { href: "/analytics", label: "Analytics", icon: "barChart" },
  { href: "/admin", label: "Admin", icon: "users" },
];

function initials(name: string): string {
  return (
    name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase())
      .join("") || "?"
  );
}

export default function AppNav() {
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<OrgUser | null>(null);

  useEffect(() => {
    // Not signed in on this tab (the token lives in sessionStorage): go to
    // the sign-in page instead of showing pages full of auth errors.
    if (!isSignedIn()) {
      router.replace("/login");
      return;
    }
    getCurrentUser()
      .then(setUser)
      .catch((err) => {
        if (err instanceof Error && /credentials|expired|token/i.test(err.message)) {
          clearToken();
          router.replace("/login");
        }
        // Any other failure (e.g. the server waking up) is not fatal for
        // the nav: it just renders without the user chip.
      });
  }, [router]);

  function handleSignOut() {
    clearToken();
    router.push("/login");
  }

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/80 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 sm:px-6">
        <Logo href="/meetings" />

        <nav className="hidden items-center gap-1 md:flex" aria-label="Main">
          {NAV_ITEMS.map((item) => {
            const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cx(
                  "rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                  active
                    ? "bg-indigo-50 text-indigo-700"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="ml-auto flex items-center gap-3">
          {user && (
            <div className="hidden items-center gap-2.5 sm:flex">
              <span
                className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-900 text-xs font-semibold text-white"
                aria-hidden="true"
              >
                {initials(user.full_name)}
              </span>
              <div className="leading-tight">
                <p className="text-[13px] font-medium text-slate-900">{user.full_name}</p>
                <p className="text-xs capitalize text-slate-500">{user.role}</p>
              </div>
            </div>
          )}
          <button
            type="button"
            onClick={handleSignOut}
            className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900"
          >
            <Icon name="logOut" className="h-4 w-4" />
            <span className="hidden sm:inline">Sign out</span>
          </button>
        </div>
      </div>

      {/* Small screens: the same links as a scrollable second row. */}
      <nav
        className="flex gap-1 overflow-x-auto border-t border-slate-100 px-4 py-2 md:hidden"
        aria-label="Main (mobile)"
      >
        {NAV_ITEMS.map((item) => {
          const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={cx(
                "whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-medium",
                active ? "bg-indigo-50 text-indigo-700" : "text-slate-600"
              )}
            >
              {item.label}
            </Link>
          );
        })}
      </nav>
    </header>
  );
}
