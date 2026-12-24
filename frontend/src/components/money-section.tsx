"use client";

import { Fragment, useEffect, useRef } from "react";
import type { MoneyMap } from "@/lib/api";
import { percent } from "@/lib/insights";

const HEAD = "py-2 text-xs font-medium tracking-wide text-muted-foreground";
const FIGURE = "py-2.5 pl-3 text-right font-mono tabular-nums whitespace-nowrap sm:pl-6";
const GROUPS = [
  { id: "source", label: "New money" },
  { id: "use", label: "The largest users" },
  { id: "fund", label: "Funds and stablecoins" },
  { id: "price", label: "What prices did" },
] as const;

function dollars(value: number): string {
  const size = Math.abs(value);
  const amount = size >= 1000 ? `${(size / 1000).toFixed(1)}T` : `${size.toFixed(size < 10 ? 1 : 0)}B`;
  return `${value >= 0 ? "+" : "−"}$${amount}`;
}

function tone(value: number | null): string {
  if (value == null) return "text-muted-foreground";
  return value >= 0 ? "text-positive" : "text-negative";
}

function Signs({ money }: { money: MoneyMap }) {
  const { checks, brief } = money;
  const previous = money.years[money.years.length - 1];
  const cell = (item: MoneyMap["checks"][number]["past"]) => (
    <>
      <span className={`block font-medium ${item.match ? "text-foreground" : "text-muted-foreground"}`}>
        {item.match == null ? "–" : item.match ? "Yes" : "No"}
      </span>
      <span className="block text-[0.6875rem] text-muted-foreground">{item.text}</span>
    </>
  );
  return (
    <div>
      <h3 className="text-sm font-semibold tracking-tight">Is AI taking crypto&apos;s money?</h3>
      <p className="mt-0.5 font-serif text-[0.9375rem] italic leading-snug text-muted-foreground">
        {brief.matches.past} of {checks.length} signs over the past year, against{" "}
        {brief.matches.previous} of {checks.length} in {previous}.
      </p>
      <table className="mt-3 w-full border-collapse text-xs sm:text-sm">
        <thead>
          <tr className="border-b border-border">
            <th className={`${HEAD} pr-3 text-left`}>Sign</th>
            <th className={`${HEAD} pl-3 text-right`}>{previous}</th>
            <th className={`${HEAD} pl-3 text-right`}>Past year</th>
          </tr>
        </thead>
        <tbody>
          {checks.map((check) => (
            <tr key={check.id} className="border-b border-border/60 align-baseline">
              <td className="py-2.5 pr-3">{check.label}</td>
              <td className="py-2.5 pl-3 text-right">{cell(check.previous)}</td>
              <td className="py-2.5 pl-3 text-right">{cell(check.past)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 font-mono text-[0.6875rem] text-muted-foreground/80">
        Crypto counts stablecoins and the largest Bitcoin and Ether funds. The last row removes the
        Nasdaq&apos;s own move.
      </p>
    </div>
  );
}

function Ledger({ money }: { money: MoneyMap }) {
  const columns = [...money.years, "past"];
  return (
    <div>
      <h3 className="text-sm font-semibold tracking-tight">Dollars added, by destination</h3>
      <p className="mt-0.5 max-w-[70ch] font-serif text-[0.9375rem] italic leading-snug text-muted-foreground">
        Buying a share only passes cash to the seller. These rows count new debt, new spending and
        new fund shares, which do take in money.
      </p>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full border-collapse text-xs sm:text-sm">
          <thead>
            <tr className="border-b border-border">
              <th className={`${HEAD} pr-3 text-left`}>Where</th>
              {columns.map((key) => (
                <th key={key} className={`${HEAD} pl-3 text-right sm:pl-6`}>
                  {key === "past" ? "Past year" : key}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {GROUPS.map((group) => {
              const rows = money.rows.filter((row) => row.group === group.id);
              if (!rows.length) return null;
              return (
                <Fragment key={group.id}>
                  <tr>
                    <th colSpan={columns.length + 1} scope="colgroup" className="pb-1 pt-5 text-left text-xs font-semibold sm:text-sm">
                      {group.label}
                    </th>
                  </tr>
                  {rows.map((row) => (
                    <tr key={row.id} className="border-b border-border/60">
                      <td className="py-2.5 pr-3">{row.label}</td>
                      {columns.map((key) => {
                        const value = row.values[key] ?? null;
                        return (
                          <td key={key} className={`${FIGURE} ${tone(value)}`}>
                            {value == null ? "–" : group.id === "price" ? percent(value) : dollars(value)}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-3 max-w-[90ch] font-mono text-[0.6875rem] text-muted-foreground/80">
        Rows overlap, since money market funds hold government debt, so they do not add up to a total.
        The AI companies are Microsoft, Alphabet, Amazon, Meta and Oracle, shown by fiscal year. U.S.
        Treasury, Federal Reserve, company accounts via Yahoo Finance, BlackRock, State Street and
        DefiLlama.
      </p>
    </div>
  );
}

/** Dollar flows into AI, crypto and the rest, with room for a related chart. */
export function MoneySection({ money, children }: { money: MoneyMap; children?: React.ReactNode }) {
  const section = useRef<HTMLElement>(null);
  // The section arrives with the data, after the browser has looked for the link target.
  useEffect(() => {
    if (window.location.hash === "#money") section.current?.scrollIntoView();
  }, []);
  return (
    <section ref={section} id="money" className="mt-8 scroll-mt-24">
      <h2 className="text-sm font-semibold tracking-tight">Where is the money going?</h2>
      <p className="mt-3 max-w-[34ch] font-serif text-2xl leading-snug tracking-tight sm:max-w-[44ch]">
        {money.brief.headline}
      </p>
      <div className="mt-3 max-w-[70ch] space-y-3 font-serif text-[1.0625rem] leading-relaxed text-muted-foreground">
        {money.brief.sentences.map((sentence) => (
          <p key={sentence}>{sentence}</p>
        ))}
      </div>
      <div className="mt-8 grid gap-10 lg:grid-cols-12">
        <div className="lg:col-span-5">
          <Signs money={money} />
        </div>
        <div className="lg:col-span-7">{children}</div>
      </div>
      <div className="mt-10">
        <Ledger money={money} />
      </div>
    </section>
  );
}
