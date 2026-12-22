import { useState } from "react";
import { fmt, fmtTime, seriesName } from "./lib/format";
import { TEXT, defaultLang, signed, span } from "./lib/verdictText";
import type { Lang } from "./lib/verdictText";
import type { Hypothesis, TestRow, VerdictVersion } from "./types";

/** The pre-registered tests of one model version (scripts/verdict.py → verdict.json). */
export function Verdict({ data, names }: { data: VerdictVersion; names: Record<string, string> }) {
  const [lang, setLang] = useState<Lang>(() => defaultLang(navigator.language));
  const t = TEXT[lang];
  const pText = (value: number | null | undefined) => (value != null && value < 0.001 ? `< ${num(0.001, 3)}` : num(value, 3));
  const date = (iso: string) =>
    new Date(`${iso}T00:00:00Z`).toLocaleDateString(lang === "cs" ? "cs-CZ" : "en-GB", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" });
  // decimal comma in Czech
  const local = (text: string) => (lang === "cs" ? text.replace(/(\d)\.(\d)/g, "$1,$2") : text);
  const diffText = (value: number) => local(signed(value));
  const ciText = (ci: [number, number] | null | undefined) => local(span(ci));
  const num = (value: number | null | undefined, digits = 2) => local(fmt(value, digits));
  const unit = (row: TestRow) => (row.metric === "wind" ? "m/s" : "°C");
  const lost = data.outages.missing;
  const groups: Hypothesis[] = ["blend", "public"];

  return (
    <section className="view verdict" lang={lang} aria-labelledby="verdict-title">
      <div className="verdict-head">
        <h2 id="verdict-title">{t.title}</h2>
        <button type="button" className="text-btn" lang={lang === "cs" ? "en" : "cs"} onClick={() => setLang(lang === "cs" ? "en" : "cs")}>
          {lang === "cs" ? "English" : "Česky"}
        </button>
      </div>
      <p className="hint">
        {t.intro(data.model_version, data.snapshot_days)}
        {data.obs_days.provisional > 0 ? ` ${t.provisional(data.obs_days.provisional, data.obs_days.total)}` : ""}
      </p>

      {groups.map((hypothesis) => (
        <div className="table-wrap" key={hypothesis}>
          <table>
            <caption>{t.hypothesis[hypothesis]}</caption>
            <thead>
              <tr>
                <th scope="col">{t.metric}</th>
                <th scope="col">{t.days}</th>
                <th scope="col">{t.difference}</th>
                <th scope="col">{t.result}</th>
              </tr>
            </thead>
            <tbody>
              {data.tests
                .filter((row) => row.hypothesis === hypothesis)
                .map((row) => (
                  <tr key={row.metric}>
                    <th scope="row">{t.metrics[row.metric]}</th>
                    <td className="num">{row.days}</td>
                    <td className="num">
                      {row.diff == null ? "—" : `${diffText(row.diff)} ${unit(row)}`}
                      <span className="ci">{ciText(row.ci4)}</span>
                    </td>
                    <td>{t.label[row.label]}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      ))}
      <p className="hint">{t.reading}</p>

      <details className="fold">
        <summary>{t.details}</summary>
        <ul>
          {data.tests.map((row) => (
            <li key={`${row.hypothesis}-${row.metric}`}>
              <strong>
                {t.metrics[row.metric]} · {t.against[row.hypothesis]}
              </strong>
              : {t.counts(row.pairs, row.excluded.without_comparator, row.excluded.too_few_hours, row.excluded.run_unavailable)}
              {row.ai_mae != null &&
                ` MAE AI ${num(row.ai_mae)}, ${t.other} ${num(row.comp_mae)} ${unit(row)}. ${t.ci14} ${ciText(row.ci14 ?? null)}. p ${pText(row.p)}, ${t.holm} ${pText(row.p_holm)}.`}
              {row.months && row.months.length > 0 &&
                ` ${t.months}: ${row.months.map((m) => `${m.month} ${diffText(m.diff)} (${m.days})`).join(", ")}.`}
              {row.chosen && row.chosen.length > 0 &&
                ` ${t.chosen}: ${row.chosen.map((m) => `${seriesName(names, m.k)} (${m.blocks})`).join(", ")}.`}
              {row.hindsight &&
                ` ${t.hindsight(seriesName(names, row.hindsight.k))} ${diffText(row.hindsight.diff)}, ${ciText(row.hindsight.ci4)}.`}
            </li>
          ))}
        </ul>
      </details>

      <details className="fold">
        <summary>{t.weak}</summary>
        {(["tmax", "tmin", "temperature", "wind"] as const).map((metric) => {
          const weak = data.weak_days[metric];
          if (!weak || weak.window_days === 0) return null;
          return (
            <div className="table-wrap" key={metric}>
              <table>
                <caption>
                  {t.metrics[metric]} · {t.window(weak.window_days)}
                </caption>
                <thead>
                  <tr>
                    <th scope="col">{t.day}</th>
                    <th scope="col">MAE AI</th>
                    <th scope="col">MAE {t.against.blend}</th>
                  </tr>
                </thead>
                {([["worst", weak.worst], ["best", weak.best]] as const).map(([kind, rows]) => (
                  <tbody key={kind}>
                    <tr>
                      <th scope="colgroup" colSpan={3}>
                        {t[kind]}
                      </th>
                    </tr>
                    {rows.map((row) => (
                      <tr key={row.day}>
                        <th scope="row">{date(row.day)}</th>
                        <td className="num">{num(row.ai_mae)}</td>
                        <td className="num">{num(row.blend_mae)}</td>
                      </tr>
                    ))}
                  </tbody>
                ))}
              </table>
            </div>
          );
        })}
        <p className="hint">{t.example}</p>
      </details>

      <details className="fold">
        <summary>{t.outages(lost.length, data.outages.expected)}</summary>
        <p className="hint">
          {lost.length ? lost.map(fmtTime).join(", ") : t.none}
          {data.outages.withdrawn.length > 0 ? ` ${t.withdrawn(data.outages.withdrawn.length)}` : ""}
        </p>
      </details>
    </section>
  );
}
