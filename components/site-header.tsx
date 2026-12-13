"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { ThemeToggle } from "@/components/theme-toggle";
import { cn } from "@/lib/utils";

const LINKS = [
  { href: "/", label: "Scoreboard" },
  { href: "/replay", label: "Replay" },
  { href: "/budget", label: "Budget" },
  { href: "/analyze", label: "Live check" },
];

export function SiteHeader() {
  const pathname = usePathname();
  return (
    <header className="border-b border-border">
      <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center gap-x-6 gap-y-3 px-4 py-4">
        <Link href="/" className="text-sm font-semibold tracking-tight">
          PR Oracle
        </Link>
        <nav className="flex min-w-0 flex-1 flex-wrap gap-x-4 gap-y-1 text-sm">
          {LINKS.map((link) => {
            const active = pathname === link.href;
            return (
              <Link
                key={link.href}
                href={link.href}
                className={cn(
                  "text-muted-foreground",
                  active && "text-foreground underline decoration-border underline-offset-4",
                )}
                aria-current={active ? "page" : undefined}
              >
                {link.label}
              </Link>
            );
          })}
        </nav>
        <ThemeToggle />
      </div>
    </header>
  );
}
