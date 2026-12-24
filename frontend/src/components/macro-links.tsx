"use client";

import { Fragment, useEffect, useRef, useState } from "react";
import { Disclosure } from "@/components/disclosure";
import type { MacroAsset, MacroFactor, MacroLink, MacroResponse } from "@/lib/api";
import { signed } from "@/lib/brief";
import { formatShortDate } from "@/lib/data-status";
import { cn } from "@/lib/utils";

const HEAD = "py-2 text-xs font-medium tracking-wide text-muted-foreground";
const FIGURE = "py-2.5 pl-2 text-right font-mono tabular-nums whitespace-nowrap sm:pl-5";
const PUSH = {
  helps: { text: "Helps", className: "font-medium text-positive" },
  hurts: { text: "Hurts", className: "font-medium text-negative" },
  flat: { text: "Little change", className: "text-muted-foreground" },
} as const;

/** A bar from the middle, right when the two rise together and left when they part. */
function LinkBar({ link }: { link: MacroLink }) {
  const width = Math.min(Math.abs(link.since), 1) * 50;
  return (
    <span aria-hidden="true" className="relative hidden h-2.5 w-20 shrink-0 border-x border-border/60 sm:block">
      <span className="absolute inset-y-[-2px] left-1/2 w-px bg-border" />
      <span
        className={cn("absolute inset-y-0", link.lasting ? "bg-foreground/80" : "bg-muted-foreground/25")}
        style={link.since < 0 ? { right: "50%", width: `${width}%` } : { left: "50%", width: `${width}%` }}
      />
    </span>
  );
}

function summary(asset: MacroAsset, tracked: number): string {
  const name = /^(S&P|Nasdaq)/.test(asset.name) ? `the ${asset.name}` : asset.name.replace(/^(Chip|Gold)/, (word) => word.toLowerCase());
  const share =
    asset.explained == null
      ? ""
      : ` Rates, the dollar, credit and oil explain about ${Math.round(asset.explained * 100)}% of its weekly moves.`;
  if (asset.lasting === 0) {
    const young = asset.since > "2021";
    return (
      (young
        ? `${asset.name} has traded only since ${formatShortDate(asset.since)}, too short to call any link lasting.`
        : `None of the ${tracked} has a lasting link with ${name}.`) + share
    );
  }
  return (
    `${asset.lasting} of ${tracked} ${asset.lasting === 1 ? "has" : "have"} a lasting link with ${name}.` + share
  );
}

/** The rows pushing the chosen asset each way, by name. */
function Pushes({ macro, asset }: { macro: MacroResponse; asset: string }) {
  return (
    <dl className="mt-4 grid max-w-3xl gap-4 sm:grid-cols-2 sm:gap-8">
      {(["helps", "hurts"] as const).map((side) => {
        const rows = macro.factors.filter((factor) => factor.push[asset] === side);
        return (
          <div key={side} className="border-t border-border pt-3">
            <dt className={`text-sm ${PUSH[side].className}`}>{side === "helps" ? "Helping now" : "Hurting now"}</dt>
            {rows.length === 0 && <dd className="mt-1 font-serif text-[1.0625rem]">Nothing</dd>}
            {rows.map((factor) => (
              <dd key={factor.id} className="mt-1 flex items-baseline justify-between gap-4 font-serif text-[1.0625rem] leading-snug">
                {factor.label}
                <span className="shrink-0 font-mono text-xs text-muted-foreground">{factor.change}</span>
              </dd>
            ))}
          </div>
        );
      })}
    </dl>
  );
}

function Row({ factor, asset }: { factor: MacroFactor; asset: string }) {
  const link = factor.links[asset];
  const push = factor.push[asset];
  return (
    <tr className="border-b border-border/60">
      <td className="py-2.5 pr-2">
        {factor.label}
        <span className="block font-mono text-[0.6875rem] text-muted-foreground sm:hidden">{factor.now}</span>
      </td>
      <td className={`${FIGURE} hidden sm:table-cell`}>{factor.now}</td>
      <td className={cn(FIGURE, factor.unusual ? "font-semibold" : "text-muted-foreground")}>{factor.change}</td>
      <td className={FIGURE}>
        {link ? (
          <span className="flex items-center justify-end gap-3">
            <LinkBar link={link} />
            <span className={cn("w-[5ch]", link.lasting ? "font-semibold" : "text-muted-foreground")}>
              {signed(link.since, 2)}
            </span>
          </span>
        ) : (
          "–"
        )}
      </td>
      <td className={cn(FIGURE, "hidden sm:table-cell", link?.recent_clear ? "font-semibold" : "text-muted-foreground")}>
        {link?.recent == null ? "–" : signed(link.recent, 2)}
      </td>
      <td className="whitespace-nowrap py-2.5 pl-2 text-right sm:pl-5">
        {push ? <span className={PUSH[push].className}>{PUSH[push].text}</span> : <span className="text-muted-foreground">–</span>}
      </td>
    </tr>
  );
}

function Matrix({ macro }: { macro: MacroResponse }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] border-collapse text-xs sm:text-sm">
        <thead>
          <tr className="border-b border-border align-bottom">
            <th className={`${HEAD} sticky left-0 bg-background pr-3 text-left`}>What</th>
            {macro.assets.map((asset) => (
              <th key={asset.id} className={`${HEAD} pl-3 text-right`}>{asset.name}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {macro.factors.map((factor) => (
            <tr key={factor.id} className="border-b border-border/60">
              <td className="sticky left-0 max-w-[11rem] bg-background py-2 pr-3 sm:max-w-none">{factor.label}</td>
              {macro.assets.map((asset) => {
                const link = factor.links[asset.id];
                return (
                  <td
                    key={asset.id}
                    className={cn(
                      "py-2 pl-3 text-right font-mono tabular-nums",
                      link?.lasting ? "font-semibold" : "text-muted-foreground/70"
                    )}
                  >
                    {link ? signed(link.since, 2) : "–"}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Every macro factor against one chosen asset. "#links-zcash" opens it on Zcash. */
export function MacroLinks({ macro }: { macro: MacroResponse }) {
  // This only mounts in the browser, once the data has loaded.
  const [chosen, setChosen] = useState(() => window.location.hash.split("#links-")[1]);
  const section = useRef<HTMLElement>(null);
  useEffect(() => {
    // The section arrives with the data, after the browser has looked for the link target.
    if (window.location.hash.startsWith("#links")) section.current?.scrollIntoView();
  }, []);
  const asset = macro.assets.find(({ id }) => id === chosen) ?? macro.assets[0];

  return (
    <section ref={section} id="links" className="mt-8 scroll-mt-24">
      <h2 className="font-serif text-2xl font-medium tracking-tight">What is helping and hurting</h2>
      <div role="group" aria-label="Choose an asset" className="mt-4 flex flex-wrap gap-x-1 gap-y-2 text-[0.8125rem]">
        {macro.assets.map(({ id, name }) => (
          <button
            key={id}
            type="button"
            aria-pressed={id === asset.id}
            onClick={() => setChosen(id)}
            className={cn(
              "rounded-sm px-2.5 py-1.5 transition-colors",
              id === asset.id
                ? "bg-foreground text-background"
                : "text-muted-foreground hover:bg-muted hover:text-foreground"
            )}
          >
            {name}
          </button>
        ))}
      </div>
      <p aria-live="polite" className="mt-4 max-w-[70ch] font-serif text-[1.0625rem] leading-relaxed">
        {summary(asset, macro.factors.length)}
      </p>
      {asset.lasting > 0 && <Pushes macro={macro} asset={asset.id} />}
      <p className="mt-6 max-w-[70ch] font-serif text-[0.9375rem] italic leading-snug text-muted-foreground">
        A link of +1 means the two always rise together, −1 means one rises when the other falls, and
        0 means no link. Dark links have kept their direction since 2015.
      </p>
      <div className="mt-4 overflow-x-auto">
        <table className="w-full border-collapse text-xs sm:text-sm">
          <thead>
            <tr className="border-b border-border align-bottom">
              <th className={`${HEAD} pr-2 text-left`}>What</th>
              <th className={`${HEAD} hidden pl-5 text-right sm:table-cell`}>Now</th>
              <th className={`${HEAD} pl-2 text-right sm:pl-5`}>13-week change</th>
              <th className={`${HEAD} pl-2 text-right sm:pl-5`}>Link with {asset.name}</th>
              <th className={`${HEAD} hidden pl-5 text-right sm:table-cell`}>Past 2 years</th>
              <th className={`${HEAD} pl-2 text-right sm:pl-5`}>Right now</th>
            </tr>
          </thead>
          <tbody>
            {macro.groups.map((group) => {
              const factors = macro.factors.filter((factor) => factor.group === group.id);
              if (!factors.length) return null;
              return (
                <Fragment key={group.id}>
                  <tr>
                    <th colSpan={6} scope="colgroup" className="pb-1 pt-5 text-left text-xs font-semibold sm:text-sm">
                      {group.label}
                    </th>
                  </tr>
                  {factors.map((factor) => (
                    <Row key={factor.id} factor={factor} asset={asset.id} />
                  ))}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-3 max-w-[90ch] font-mono text-[0.6875rem] text-muted-foreground/80">
        Bold changes are large for that row. &ldquo;Right now&rdquo; is filled in only for lasting links.
      </p>
      <div className="mt-8">
        <Disclosure title="Every link at once" summary="All assets side by side, since 2015.">
          <Matrix macro={macro} />
        </Disclosure>
        <Disclosure title="How this is measured">
          <div className="max-w-[80ch] space-y-3 font-serif text-[1.0625rem] leading-relaxed">
            <p>
              Each row is measured by its change over 13 weeks and compared with the asset&apos;s move over
              the same 13 weeks, every week since 2015 or since the asset began trading.
            </p>
            <p>
              A link is lasting when it points the same way in at least three quarters of the two-year
              stretches and is stronger than overlapping data alone would produce. A row helps or hurts when
              it has a lasting link and has moved by at least a quarter of its normal amount.
            </p>
            <p>
              The share of weekly moves explained uses the dollar, the 10-year yield after inflation,
              expected inflation, the corporate bond spread and oil together.
            </p>
          </div>
        </Disclosure>
      </div>
    </section>
  );
}
