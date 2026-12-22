"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, useEffect } from "react";

import { Spinner } from "@/components/ui";
import { useAuth } from "@/lib/auth";

const NAV = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/documents", label: "My CVs" },
  { href: "/job-offers", label: "Job offers" },
  { href: "/matches", label: "Skill match" },
  { href: "/progress", label: "Progress" },
  { href: "/interviews/new", label: "New interview" },
];

/** Layout of every signed-in page; sends visitors without a session to /login. */
export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, loading, logout } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  const signedIn = !loading && !!user;

  return (
    <div className="flex flex-1 flex-col">
      <header className="border-b border-slate-200 bg-white">
        <nav className="mx-auto flex max-w-5xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <Link href="/dashboard" className="font-semibold text-slate-900">
            🥋 Interview Dojo
          </Link>
          {/* The current path is only known at request time: stream it in. */}
          <Suspense fallback={<div className="flex-1" />}>
            <NavLinks />
          </Suspense>
          <div className="flex items-center gap-3 text-sm">
            <span className="text-slate-500">{user?.full_name}</span>
            <button onClick={logout} className="text-slate-600 hover:text-slate-900">
              Sign out
            </button>
          </div>
        </nav>
      </header>
      {/* Always render the page (Next.js validates every segment for instant navigation),
          but keep it hidden until we know who is signed in. */}
      {!signedIn && (
        <div className="flex flex-1 items-center justify-center text-slate-400">
          <Spinner className="size-6" />
        </div>
      )}
      <main className={`mx-auto w-full max-w-5xl flex-1 px-4 py-8 ${signedIn ? "" : "hidden"}`}>{children}</main>
    </div>
  );
}

function NavLinks() {
  const pathname = usePathname();
  return (
    <div className="flex flex-1 flex-wrap gap-1">
      {NAV.map((item) => {
        const active =
          pathname === item.href || (item.href !== "/interviews/new" && pathname.startsWith(item.href + "/"));
        return (
          <Link
            key={item.href}
            href={item.href}
            className={`rounded-md px-3 py-1.5 text-sm ${active ? "bg-indigo-50 font-medium text-indigo-700" : "text-slate-600 hover:bg-slate-100"}`}
          >
            {item.label}
          </Link>
        );
      })}
    </div>
  );
}
