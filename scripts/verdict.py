"""The pre-registered tests (rules R3, R6, R7, R8, R12) for one model version.

Input: the long table of D+1 pairs that have an observation, after R1 (``derive_pages.pairs_frame``):
``snap_id, snap_day, station_id, valid_time, variable, lead, series, value, obs``. How the rules are
read is written down in ``preregistration/v1-addendum-2026-12-22.md``; the constants below follow it.
Polars and the standard library only.
"""

from __future__ import annotations

import math
import random
from datetime import date, timedelta

import polars as pl

LEAD = 1
#: metric -> (variable, daily aggregation or None for hourly pairs)
METRICS = {
    "tmax": ("temperature_2m", "max"),
    "tmin": ("temperature_2m", "min"),
    "temperature": ("temperature_2m", None),
    "wind": ("wind_speed_10m", None),
}
HYPOTHESES = ("blend", "public")
TESTS = len(METRICS) * len(HYPOTHESES)
NOT_PUBLIC = ("ai", "blend", "combined", "reference")
MIN_HOURS = 20  # hours of the 24 h window a Tmax / Tmin needs
COVERAGE = 0.8  # a public candidate needs this share of the AI's pairs
BLOCKS = (4, 14)
REPLICATES = 10_000
SEED = 20261222
ALPHA = 0.05
PRELIMINARY_DAYS = 30
WORKS_DAYS = 60
MONTH_DAYS = 10
WINDOW_DAYS = 30
EXTREMES_N = 5

KEY = ["snap_id", "snap_day", "station_id"]


# ---- pairs -----------------------------------------------------------------------------------


def pairs(long: pl.DataFrame, comp: str, aggregate: str | None) -> pl.DataFrame:
    """The common pairs of the AI and ``comp`` (R3): ``snap_day, station_id, ai, comp, obs``.
    ``aggregate`` turns the common hours of one snapshot and station into one Tmax or Tmin."""
    hour = [*KEY, "valid_time"]
    ai = long.filter(pl.col("series") == "ai").select(*hour, pl.col("value").alias("ai"), "obs")
    other = long.filter(pl.col("series") == comp).select(*hour, pl.col("value").alias("comp"))
    out = ai.join(other, on=hour, how="inner").drop_nulls()
    if aggregate is None:
        return out
    agg = [getattr(pl.col(c), aggregate)() for c in ("ai", "comp", "obs")]
    return out.group_by(KEY).agg(*agg, pl.len().alias("n")).filter(pl.col("n") >= MIN_HOURS).drop("n")


def ai_pairs(long: pl.DataFrame, aggregate: str | None) -> tuple[int, int]:
    """(pairs the AI has an observation for, station-snapshots dropped for too few hours)."""
    ai = long.filter(pl.col("series") == "ai")
    if aggregate is None:
        return ai.height, 0
    counts = ai.group_by(KEY).len()
    full = counts.filter(pl.col("len") >= MIN_HOURS).height
    return full, counts.height - full


def daily(frame: pl.DataFrame) -> dict[date, tuple[float, float, int]]:
    """Per snapshot day: (sum of |AI error|, sum of |comparator error|, number of pairs)."""
    table = frame.group_by("snap_day").agg(
        (pl.col("ai") - pl.col("obs")).abs().sum().alias("a"),
        (pl.col("comp") - pl.col("obs")).abs().sum().alias("c"),
        pl.len().alias("n"),
    )
    return {date.fromisoformat(day): (float(a), float(c), int(n)) for day, a, c, n in table.iter_rows()}


# ---- statistics ------------------------------------------------------------------------------


def totals(days: dict[date, tuple[float, float, int]]) -> tuple[float, float, int]:
    return (sum(v[0] for v in days.values()), sum(v[1] for v in days.values()), sum(v[2] for v in days.values()))


def calendar(days: dict[date, tuple[float, float, int]]) -> tuple[list[float], list[int]]:
    """Daily (sum of error differences, pairs) on every calendar day of the span; gaps are zeros."""
    first, last = min(days), max(days)
    diff, count = [], []
    for i in range((last - first).days + 1):
        a, c, n = days.get(first + timedelta(days=i), (0.0, 0.0, 0))
        diff.append(a - c)
        count.append(n)
    return diff, count


def block_bootstrap(diff: list[float], count: list[int], block: int, seed: str,
                    replicates: int = REPLICATES) -> list[float] | None:  # fmt: skip
    """Sorted replicates of the pooled mean difference, circular moving blocks of ``block`` days.
    None when the span is shorter than two blocks."""
    n = len(diff)
    if n < 2 * block:
        return None
    whole = math.ceil(n / block)
    rest = n - (whole - 1) * block  # the last block is cut so that a draw has n days
    sum_d, sum_n = [0.0], [0]
    for i in range(n + block):
        sum_d.append(sum_d[-1] + diff[i % n])
        sum_n.append(sum_n[-1] + count[i % n])
    rng = random.Random(seed)
    out = []
    for _ in range(replicates):
        d, c = 0.0, 0
        for b in range(whole):
            i = rng.randrange(n)
            j = i + (block if b < whole - 1 else rest)
            d += sum_d[j] - sum_d[i]
            c += sum_n[j] - sum_n[i]
        if c:
            out.append(d / c)
    out.sort()
    return out


def interval(reps: list[float] | None) -> list[float] | None:
    """95 % percentile interval."""
    if not reps:
        return None
    n = len(reps)
    return [round(reps[int(0.025 * (n - 1))], 3), round(reps[math.ceil(0.975 * (n - 1))], 3)]


def p_value(reps: list[float] | None) -> float | None:
    """Two-sided: twice the smaller share of replicates on one side of zero."""
    if not reps:
        return None
    below = sum(r <= 0 for r in reps)
    above = sum(r >= 0 for r in reps)
    return min(1.0, 2 * (min(below, above) + 1) / (len(reps) + 1))


def holm(p: list[float | None], m: int = TESTS) -> list[float | None]:
    """Holm step-down adjusted p-values over a family of ``m`` tests (a test without a p counts in ``m``)."""
    order = sorted((value, i) for i, value in enumerate(p) if value is not None)
    out: list[float | None] = [None] * len(p)
    running = 0.0
    for rank, (value, i) in enumerate(order):
        running = max(running, min(1.0, (m - rank) * value))
        out[i] = running
    return out


def monthly(days: dict[date, tuple[float, float, int]]) -> list[dict]:
    months: dict[str, dict] = {}
    for day, value in days.items():
        months.setdefault(f"{day:%Y-%m}", {})[day] = value
    out = []
    for month, group in sorted(months.items()):
        a, c, n = totals(group)
        out.append({"month": month, "days": len(group), "diff": round((a - c) / n, 3)})
    return out


def stable(months: list[dict]) -> bool:
    full = [m for m in months if m["days"] >= MONTH_DAYS]
    return len(full) >= 2 and all(m["diff"] < 0 for m in full)


def label(hypothesis: str, n_days: int, ci4: list[float] | None, p_holm: float | None, is_stable: bool) -> str:
    """R7. ``works`` exists only for the test against the blend."""
    if n_days < PRELIMINARY_DAYS:
        return "not_enough_data"
    if n_days < WORKS_DAYS:
        return "preliminary"
    significant = ci4 is not None and p_holm is not None and p_holm < ALPHA
    if significant and ci4[1] < 0 and is_stable:
        return "works" if hypothesis == "blend" else "lower_error"
    if significant and ci4[0] > 0:
        return "higher_error"
    return "not_shown"


# ---- the best public model -------------------------------------------------------------------


def candidates(long: pl.DataFrame, aggregate: str | None) -> dict[str, pl.DataFrame]:
    """Every public model with a value on at least ``COVERAGE`` of the AI's pairs."""
    total, _ = ai_pairs(long, aggregate)
    out = {}
    for name in sorted(set(long["series"].unique().to_list()) - set(NOT_PUBLIC)):
        frame = pairs(long, name, aggregate)
        if frame.height and frame.height >= COVERAGE * total:
            out[name] = frame
    return out


def _best(per_model: dict[str, dict], use) -> str | None:
    """The model with the lowest mean (|model error| - |AI error|) on the days ``use`` accepts."""
    scores = []
    for name, days in per_model.items():
        a, c, n = totals({d: v for d, v in days.items() if use(d)})
        if n:
            scores.append(((c - a) / n, name))
    return min(scores)[1] if scores else None


def cross_fitted(per_model: dict[str, dict], first: date) -> tuple[dict, dict[str, int]]:
    """For each 4-day block, the model that did best on all the other blocks (the choice never sees
    the days it is judged on). Returns the per-day sums and the number of blocks each model served."""
    def block(day: date) -> int:
        return (day - first).days // BLOCKS[0]

    out, chosen = {}, {}
    for b in sorted({block(d) for days in per_model.values() for d in days}):
        name = _best(per_model, lambda d: block(d) != b)
        if name is None:
            continue
        served = {d: v for d, v in per_model[name].items() if block(d) == b}
        if served:
            out.update(served)
            chosen[name] = chosen.get(name, 0) + 1
    return out, chosen


# ---- one model version -----------------------------------------------------------------------


def _test(days: dict, seed: str) -> dict:
    a, c, n = totals(days)
    diff, count = calendar(days)
    reps = {b: block_bootstrap(diff, count, b, f"{SEED}|{seed}|{b}") for b in BLOCKS}
    months = monthly(days)
    return {
        "days": len(days), "pairs": n, "ai_mae": round(a / n, 3), "comp_mae": round(c / n, 3),
        "diff": round((a - c) / n, 3), "ci4": interval(reps[4]), "ci14": interval(reps[14]),
        "p": p_value(reps[4]), "months": months, "stable": stable(months),
    }  # fmt: skip


def weak_days(long: pl.DataFrame, aggregate: str | None, names: dict[str, str]) -> dict:
    """R12: the worst and the best days of the last 30 scored ones, by the AI's MAE of the day."""
    days = daily(pairs(long, "blend", aggregate))
    rows = [{"day": d.isoformat(), "ai_mae": round(a / n, 2), "blend_mae": round(c / n, 2)}
            for d, (a, c, n) in sorted(days.items())[-WINDOW_DAYS:]]  # fmt: skip
    ranked = sorted(rows, key=lambda r: (r["ai_mae"], r["day"]))
    k = min(EXTREMES_N, len(ranked) // 2)
    return {"window_days": len(rows), "best": ranked[:k], "worst": ranked[len(ranked) - k:][::-1]}


def evaluate(long: pl.DataFrame, names: dict[str, str], seed: str, dropped: dict[str, dict[str, int]] | None = None) -> dict:
    """``long``: the D+1 pairs of one model version. ``dropped``: variable -> series -> values dropped
    at D+1 because the run was not available (R1)."""
    rows, weak = [], {}
    for metric, (variable, aggregate) in METRICS.items():
        sub = long.filter(pl.col("variable") == variable) if not long.is_empty() else long
        if sub.is_empty():
            rows.extend({"hypothesis": h, "metric": metric, "days": 0, "pairs": 0} for h in HYPOTHESES)
            continue
        total, short = ai_pairs(sub, aggregate)
        per_model = {m: daily(f) for m, f in candidates(sub, aggregate).items()}
        all_days = daily(pairs(sub, "ai", aggregate))
        for hypothesis in HYPOTHESES:
            row: dict = {"hypothesis": hypothesis, "metric": metric}
            extra: dict = {}
            if hypothesis == "blend":
                days = daily(pairs(sub, "blend", aggregate))
            else:
                days, chosen = cross_fitted(per_model, min(all_days)) if all_days else ({}, {})
                extra["chosen"] = [{"k": k, "n": names.get(k, k), "blocks": v}
                                   for k, v in sorted(chosen.items(), key=lambda kv: (-kv[1], kv[0]))]  # fmt: skip
                top = _best(per_model, lambda d: True)
                if top:
                    hind = _test(per_model[top], f"{seed}|{metric}|hindsight")
                    extra["hindsight"] = {"k": top, "n": names.get(top, top),
                                          **{k: hind[k] for k in ("days", "pairs", "diff", "ci4", "ci14")}}  # fmt: skip
            if days:
                row |= _test(days, f"{seed}|{metric}|{hypothesis}")
            else:
                row |= {"days": 0, "pairs": 0}
            row |= extra
            row["excluded"] = {
                "ai_pairs": total,
                "without_comparator": total - row["pairs"],
                "too_few_hours": short,
                "run_unavailable": sum(v for k, v in (dropped or {}).get(variable, {}).items()
                                       if hypothesis == "public" or k == "blend"),  # fmt: skip
            }
            rows.append(row)
        weak[metric] = weak_days(sub, aggregate, names)
    for row, adjusted in zip(rows, holm([r.get("p") for r in rows])):
        row["p_holm"] = None if adjusted is None else round(adjusted, 4)
        row["label"] = label(row["hypothesis"], row["days"], row.get("ci4"), adjusted, row.get("stable", False))
        if row.get("p") is not None:
            row["p"] = round(row["p"], 4)
    return {"tests": rows, "weak_days": weak}
