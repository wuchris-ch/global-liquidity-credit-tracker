import Link from "next/link";
import type {
  AheadResponse,
  BacktestResponse,
  CryptoResponse,
  DriversResponse,
  FedWatchResponse,
  FlowsResponse,
  MacroResponse,
} from "@/lib/api";
import { formatShortDate } from "@/lib/data-status";
import { rankedByFlow } from "@/lib/flows-brief";
import { driverAnswer, driversSentence, percent, stablecoinSentence, trendHeadline } from "@/lib/insights";

interface AtAGlanceProps {
  drivers?: DriversResponse;
  fed?: FedWatchResponse;
  flows?: FlowsResponse | null;
  crypto?: CryptoResponse;
  macro?: MacroResponse;
  ahead?: AheadResponse;
  backtest?: BacktestResponse | null;
}

interface Answer {
  question: string;
  answer: string;
  detail: string;
  href: string;
  link: string;
}

function answers({ drivers, fed, flows, crypto, macro, ahead, backtest }: AtAGlanceProps): Answer[] {
  const rows: Answer[] = [];
  const driver = driverAnswer(drivers);
  if (driver) {
    rows.push({
      question: "What is driving it?",
      answer: driver,
      detail: driversSentence(drivers) ?? "",
      href: "/glci",
      link: "See every input",
    });
  }

  if (fed) {
    rows.push({
      question: "What is the Fed doing?",
      answer: fed.brief.headline,
      detail: fed.brief.sentences
        .filter((text) => text.startsWith("Reserve management") || text.startsWith("Net liquidity"))
        .join(" "),
      href: "/fed",
      link: "See where the money came from",
    });
    if (ahead?.rates || ahead?.liquidity) {
      rows.push({
        question: "What comes next?",
        answer: ahead.rates?.headline ?? ahead.liquidity?.headline ?? "",
        detail: [ahead.rates?.next.text, ahead.rates ? ahead.liquidity?.headline : null].filter(Boolean).join(" "),
        href: ahead.rates ? "/fed#expected" : "/fed#ahead",
        link: "See the expected path",
      });
    }
    if (fed.printing) {
      rows.push({
        question: "Is money printing lifting markets?",
        answer: fed.printing.brief.answer,
        detail: [fed.printing.brief.sentences[0].split(". ")[0] + ".", fed.printing.brief.sentences.at(-1)].join(" "),
        href: "/fed#printing",
        link: "Compare every program",
      });
    }
  }

  if (macro) {
    rows.push({
      question: "What about the rest of the world?",
      answer: macro.brief.headline,
      detail: macro.brief.sentences[0],
      href: "/macro",
      link: "See the full macro picture",
    });
  }

  const byReturn = (flows?.destinations ?? [])
    .filter((item) => item.ret_13w != null)
    .sort((a, b) => (b.ret_13w ?? 0) - (a.ret_13w ?? 0));
  if (flows && byReturn.length > 1) {
    const [best, worst] = [byReturn[0], byReturn[byReturn.length - 1]];
    const unusual = rankedByFlow(flows.destinations).at(-1);
    rows.push({
      question: "What is leading markets?",
      answer: `${best.name}, ${percent(best.ret_13w)} over 13 weeks.`,
      detail:
        `${worst.name} fell the most, ${percent(worst.ret_13w)}.` +
        (unusual && unusual.id !== worst.id
          ? ` ${unusual.name} at ${percent(unusual.ret_13w)} is the weakest against its own history.`
          : "") +
        ` Closing prices to ${formatShortDate(flows.as_of)}.`,
      href: "/flows",
      link: "See every asset ranked",
    });
  }

  if (crypto) {
    const moves = crypto.assets
      .filter((coin) => coin.returns["1"] != null)
      .map((coin) => `${coin.name} ${percent(coin.returns["1"])}`);
    rows.push({
      question: "What about crypto?",
      answer: `${moves.join(" and ")} this week.`,
      detail: [trendHeadline(crypto.trend), stablecoinSentence(crypto.stablecoins), flows?.money?.brief.short]
        .filter(Boolean)
        .join(" "),
      href: "/crypto",
      link: "See Zcash and Ethena",
    });
  }

  const gaps = (backtest?.assets ?? []).flatMap((asset) => Object.values(asset.regime_gaps ?? {}));
  const tested = gaps.filter((gap) => gap.p_value != null).length;
  if (tested > 0) {
    const supported = gaps.filter((gap) => gap.supported).length;
    rows.push({
      question: "Does this predict returns?",
      answer:
        supported === 0
          ? "Not reliably. Use it as context."
          : `In ${supported} of ${tested} cases tested, yes.`,
      detail:
        supported === 0
          ? `We tested ${tested} asset and holding-period pairs, and none holds up.`
          : "Only those cases hold up after correcting for the number of tests.",
      href: "/playbook",
      link: "See the evidence",
    });
  }
  return rows;
}

/** The questions a reader arrives with, each answered in one line. */
export function AtAGlance(props: AtAGlanceProps) {
  return (
    <ul className="divide-y divide-border border-y border-border">
      {answers(props).map((row) => (
        <li key={row.question}>
          <Link
            href={row.href}
            className="group grid gap-x-8 gap-y-1 py-5 sm:grid-cols-12 sm:items-baseline"
          >
            <span className="text-sm text-muted-foreground sm:col-span-3">{row.question}</span>
            <span className="sm:col-span-6">
              <span className="block font-serif text-xl leading-snug tracking-tight">{row.answer}</span>
              {row.detail && (
                <span className="mt-1 block font-serif leading-relaxed text-muted-foreground">
                  {row.detail}
                </span>
              )}
            </span>
            <span className="whitespace-nowrap text-sm text-primary underline-offset-4 group-hover:underline sm:col-span-3 sm:text-right">
              {row.link} →
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
