import type { Hypothesis, Metric, VerdictLabel } from "../types";

export type Lang = "cs" | "en";

export function defaultLang(browser: string): Lang {
  return /^(cs|sk)\b/i.test(browser) ? "cs" : "en";
}

export function signed(value: number): string {
  const text = value.toFixed(2);
  if (text === "0.00" || text === "-0.00") return "0.00";
  return value > 0 ? `+${text}` : text.replace("-", "−");
}

export function span(ci: [number, number] | null | undefined): string {
  return ci ? `${signed(ci[0])} … ${signed(ci[1])}` : "—";
}

type Text = {
  title: string;
  intro: (version: string, days: number) => string;
  provisional: (days: number, total: number) => string;
  hypothesis: Record<Hypothesis, string>;
  against: Record<Hypothesis, string>;
  metric: string;
  metrics: Record<Metric, string>;
  days: string;
  difference: string;
  result: string;
  label: Record<VerdictLabel, string>;
  reading: string;
  details: string;
  counts: (pairs: number, without: number, short: number, late: number) => string;
  other: string;
  ci14: string;
  holm: string;
  months: string;
  chosen: string;
  hindsight: (name: string) => string;
  weak: string;
  window: (days: number) => string;
  day: string;
  worst: string;
  best: string;
  example: string;
  outages: (missing: number, expected: number) => string;
  none: string;
  withdrawn: (n: number) => string;
};

export const TEXT: Record<Lang, Text> = {
  cs: {
    title: "Verdikt podle předem daných pravidel",
    intro: (version, days) => `D+1 (24–47 h po snímku), verze modelu ${version}, dní se snímky: ${days}. Každá verze se počítá zvlášť od nuly.`,
    provisional: (days, total) => `Předběžná data: ${days} z ${total} dní měření ČHMÚ ještě neprošlo kontrolou.`,
    hypothesis: {
      blend: "Hypotéza 1: AI má menší chybu než naše směs",
      public: "Hypotéza 2: AI má menší chybu než nejlepší veřejný model",
    },
    against: { blend: "naše směs", public: "nejlepší veřejný model" },
    metric: "Veličina",
    metrics: { tmax: "Denní maximum", tmin: "Denní minimum", temperature: "Teplota po hodinách", wind: "Vítr po hodinách" },
    days: "Dní",
    difference: "MAE AI − druhý (95% interval)",
    result: "Štítek",
    label: {
      not_enough_data: "Málo dat",
      preliminary: "Předběžné",
      works: "Funguje (R7)",
      lower_error: "AI má menší chybu",
      higher_error: "AI má větší chybu",
      not_shown: "Neprokázáno",
    },
    reading:
      "Záporný rozdíl znamená menší chybu AI. Pod 30 dní je dat málo, 30–59 dní je předběžných. „Funguje“ smí stát jen u veličiny proti směsi: po 60 dnech, s celým intervalem pod nulou, po Holmově korekci a stabilně po měsících. Neplatí pro AI jako celek.",
    details: "Podrobnosti testů a vyřazené páry",
    counts: (pairs, without, short, late) =>
      `párů ${pairs}; bez hodnoty druhého ${without}; oken (stanice a snímek) s méně než 20 hodinami ${short}; hodnot z nedostupných běhů ${late}.`,
    other: "druhý",
    ci14: "Interval se 14denními bloky:",
    holm: "po Holmovi",
    months: "Po měsících (dní)",
    chosen: "Vybrané modely (počet bloků)",
    hindsight: (name) => `Zpětně nejlepší model (${name}), rozdíl:`,
    weak: "Nejhorší a nejlepší dny AI",
    window: (days) => `posledních ${days} vyhodnocených dní`,
    day: "Den",
    worst: "Nejhorší",
    best: "Nejlepší",
    example:
      "Dokumentovaný příklad (R12): 19. a 20. 10. 2026 byla AI v denním maximu 11. a 12. z 21. Tyto dny jsou před začátkem ověřovaného logu.",
    outages: (missing, expected) => `Výpadky: chybí ${missing} z ${expected} snímků`,
    none: "Žádný chybějící snímek.",
    withdrawn: (n) => `Stažené snímky (nehodnotí se): ${n}.`,
  },
  en: {
    title: "Verdict by the rules fixed in advance",
    intro: (version, days) => `D+1 (24–47 h after the snapshot), model version ${version}, days with snapshots: ${days}. Each version is counted on its own from zero.`,
    provisional: (days, total) => `Provisional data: ${days} of ${total} days of ČHMÚ observations are not yet quality-controlled.`,
    hypothesis: {
      blend: "Hypothesis 1: the AI has a lower error than our blend",
      public: "Hypothesis 2: the AI has a lower error than the best public model",
    },
    against: { blend: "our blend", public: "best public model" },
    metric: "Variable",
    metrics: { tmax: "Daily maximum", tmin: "Daily minimum", temperature: "Hourly temperature", wind: "Hourly wind" },
    days: "Days",
    difference: "MAE AI − other (95% interval)",
    result: "Label",
    label: {
      not_enough_data: "Not enough data",
      preliminary: "Preliminary",
      works: "Works (R7)",
      lower_error: "AI has the lower error",
      higher_error: "AI has the larger error",
      not_shown: "Not shown",
    },
    reading:
      "A negative difference means the AI's error is lower. Under 30 days there is not enough data; 30–59 days are preliminary. “Works” may appear only for one variable against the blend: after 60 days, with the whole interval below zero, after the Holm correction and stable across months. It is not a claim about the AI as a whole.",
    details: "Test details and excluded pairs",
    counts: (pairs, without, short, late) =>
      `${pairs} pairs; without the other value ${without}; station-snapshot windows with under 20 hours ${short}; values from unavailable runs ${late}.`,
    other: "other",
    ci14: "Interval with 14-day blocks:",
    holm: "after Holm",
    months: "By month (days)",
    chosen: "Models chosen (number of blocks)",
    hindsight: (name) => `Best model in hindsight (${name}), difference:`,
    weak: "The AI's worst and best days",
    window: (days) => `last ${days} scored days`,
    day: "Day",
    worst: "Worst",
    best: "Best",
    example:
      "Documented example (R12): on 19 and 20 October 2026 the AI ranked 11th and 12th of 21 for the daily maximum. These days are before the verified log begins.",
    outages: (missing, expected) => `Outages: ${missing} of ${expected} snapshots missing`,
    none: "No missing snapshot.",
    withdrawn: (n) => `Withdrawn snapshots (not scored): ${n}.`,
  },
};
