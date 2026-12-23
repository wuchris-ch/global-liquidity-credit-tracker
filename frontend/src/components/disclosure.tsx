interface DisclosureProps {
  title: string;
  /** One line shown while closed, so the reader knows whether to open it. */
  summary?: string;
  children: React.ReactNode;
}

/** Collapsed detail for readers who want the method behind a page. */
export function Disclosure({ title, summary, children }: DisclosureProps) {
  return (
    <details className="group border-y border-border">
      <summary className="flex cursor-pointer list-none items-baseline justify-between gap-4 py-4 [&::-webkit-details-marker]:hidden">
        <span>
          <span className="text-sm font-semibold tracking-tight">{title}</span>
          {summary && (
            <span className="mt-0.5 block font-serif text-[0.9375rem] text-muted-foreground">
              {summary}
            </span>
          )}
        </span>
        <span className="shrink-0 font-mono text-xs text-primary">
          <span className="group-open:hidden">Show</span>
          <span className="hidden group-open:inline">Hide</span>
        </span>
      </summary>
      <div className="pb-6">{children}</div>
    </details>
  );
}
