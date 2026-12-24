"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";

interface Section {
  href: string;
  label: string;
  /** Pages grouped under this section, shown as a second row. */
  pages?: { href: string; label: string }[];
}

const SECTIONS: Section[] = [
  { href: "/", label: "Today" },
  {
    href: "/fed",
    label: "The Fed",
    pages: [
      { href: "/fed", label: "What it is doing" },
      { href: "/plumbing", label: "Money market charts" },
    ],
  },
  {
    href: "/macro",
    label: "Macro",
    pages: [
      { href: "/macro", label: "The full picture" },
      { href: "/glci", label: "The liquidity index" },
    ],
  },
  {
    href: "/flows",
    label: "Markets",
    pages: [
      { href: "/flows", label: "What is leading" },
      { href: "/stress", label: "Stress test" },
      { href: "/playbook", label: "What history says" },
    ],
  },
  { href: "/crypto", label: "Crypto" },
  {
    href: "/explorer",
    label: "Explore",
    pages: [
      { href: "/explorer", label: "Compare series" },
      { href: "/research", label: "Research" },
    ],
  },
];

function matches(pathname: string, href: string) {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

function isActive(pathname: string, section: Section) {
  return (section.pages ?? [section]).some(({ href }) => matches(pathname, href));
}

export function Masthead() {
  const pathname = usePathname();
  const pages = SECTIONS.find((section) => isActive(pathname, section))?.pages;
  const today = new Date().toLocaleDateString("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  });

  return (
    <header className="border-b border-border bg-background">
      <div className="mx-auto w-full max-w-6xl px-4 sm:px-8">
        <div className="flex items-baseline justify-between gap-4 pt-5 pb-3 sm:pt-7">
          <Link href="/" className="min-w-0">
            <span className="font-serif text-xl font-medium tracking-tight sm:text-2xl">
              Global Liquidity <span className="text-muted-foreground">&amp;</span> Credit
            </span>
          </Link>
          <time
            dateTime={new Date().toISOString().slice(0, 10)}
            className="hidden shrink-0 font-mono text-xs text-muted-foreground sm:block"
          >
            {today}
          </time>
        </div>
        <nav aria-label="Sections" className="-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
          <ul className="flex justify-between gap-4 sm:justify-start sm:gap-7">
            {SECTIONS.map((section) => {
              const active = isActive(pathname, section);
              return (
                <li key={section.href} className="shrink-0">
                  <Link
                    href={section.href}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "block border-b-2 py-2.5 text-[0.8125rem] font-medium tracking-wide transition-colors sm:text-sm",
                      active
                        ? "border-foreground text-foreground"
                        : "border-transparent text-muted-foreground hover:text-foreground"
                    )}
                  >
                    {section.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
      </div>
      {pages && (
        <nav aria-label="Pages in this section" className="border-t border-border">
          <ul className="mx-auto flex w-full max-w-6xl gap-6 px-4 sm:px-8">
            {pages.map(({ href, label }) => {
              const active = matches(pathname, href);
              return (
                <li key={href}>
                  <Link
                    href={href}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "block py-2.5 text-[0.8125rem] transition-colors",
                      active
                        ? "font-medium text-foreground"
                        : "text-muted-foreground hover:text-foreground"
                    )}
                  >
                    {label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
      )}
    </header>
  );
}
