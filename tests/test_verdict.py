"""The pre-registered tests (scripts/verdict.py) and the version split on synthetic data."""

import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import polars as pl
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import derive_pages as dp  # noqa: E402
import model_versions as mv  # noqa: E402
import score_stations as ss  # noqa: E402
import verdict  # noqa: E402

UTC = timezone.utc
ST = "0-20000-0-11406"
START = datetime(2026, 10, 25, tzinfo=UTC)
VARIABLES = ("temperature_2m", "wind_speed_10m")


@pytest.fixture(autouse=True)
def fewer_draws(monkeypatch):
    monkeypatch.setattr(verdict, "REPLICATES", 500)
    monkeypatch.setattr(verdict.block_bootstrap, "__defaults__", (500,))


def pairs_long(days: int, errors: dict[str, float], noise: float = 0.3, skip: set[int] = frozenset(),
               hours: int = 24, seed: int = 1, start: datetime = START) -> pl.DataFrame:  # fmt: skip
    """One snapshot a day, one station. ``errors``: the size of each series' error; the sign and the
    size are jittered, the same jitter for every series with the same size."""
    rows = []
    for d in range(days):
        if d in skip:
            continue
        snap = start + timedelta(days=d)
        for h in range(24, 24 + hours):
            obs = 10.0 + (h % 24) / 2
            for series, size in errors.items():
                jitter = random.Random(f"{seed}|{d}|{h}|{series}").uniform(-noise, noise)
                for variable in VARIABLES:
                    rows.append((f"{snap:%Y%m%dT%H%MZ}", f"{snap:%Y-%m-%d}", ST, snap + timedelta(hours=h),
                                 variable, 1, series, obs + size + jitter, obs))  # fmt: skip
    return pl.DataFrame(rows, orient="row", schema=["snap_id", "snap_day", "station_id", "valid_time", "variable",
                                                    "lead", "series", "value", "obs"])  # fmt: skip


def by_key(result: dict) -> dict:
    return {(r["hypothesis"], r["metric"]): r for r in result["tests"]}


def test_known_difference_works_only_against_the_blend():
    long = pairs_long(75, {"ai": 0.5, "blend": 1.5, "model_a": 2.0, "model_b": 3.0})
    rows = by_key(verdict.evaluate(long, {}, "s"))
    assert len(rows) == verdict.TESTS
    r = rows[("blend", "temperature")]
    assert r["days"] == 75 and r["pairs"] == 75 * 24
    assert r["diff"] == pytest.approx(-1.0, abs=0.05)
    assert r["ci4"][1] < 0 and r["ci14"][1] < 0 and r["p_holm"] < 0.05 and r["stable"]
    assert r["label"] == "works"
    for metric in ("tmax", "tmin", "wind"):
        assert rows[("blend", metric)]["label"] == "works"
    public = rows[("public", "temperature")]
    assert public["chosen"][0]["k"] == "model_a" and public["hindsight"]["k"] == "model_a"
    assert public["label"] == "lower_error"  # never "works" against the public model


def test_no_difference_is_not_shown():
    long = pairs_long(75, {"ai": 1.0, "blend": 1.0, "model_a": 1.0})
    for row in verdict.evaluate(long, {}, "s")["tests"]:
        assert row["ci4"][0] < 0 < row["ci4"][1]
        assert row["label"] == "not_shown"


def test_a_worse_ai_is_reported_as_worse():
    long = pairs_long(75, {"ai": 2.0, "blend": 1.0, "model_a": 1.0})
    assert {r["label"] for r in verdict.evaluate(long, {}, "s")["tests"]} == {"higher_error"}


@pytest.mark.parametrize("days, expected", [(29, "not_enough_data"), (30, "preliminary"), (59, "preliminary")])
def test_labels_below_sixty_days_say_nothing_about_working(days, expected):
    long = pairs_long(days, {"ai": 0.5, "blend": 1.5, "model_a": 1.5})
    assert {r["label"] for r in verdict.evaluate(long, {}, "s")["tests"]} == {expected}


def test_one_month_against_stops_works():
    good = pairs_long(68, {"ai": 0.5, "blend": 1.5})  # 25 Oct - 31 Dec
    bad = pairs_long(12, {"ai": 1.2, "blend": 1.0}, start=START + timedelta(days=68))  # January
    row = by_key(verdict.evaluate(pl.concat([good, bad]), {}, "s"))[("blend", "temperature")]
    assert row["ci4"][1] < 0 and not row["stable"]
    assert row["label"] == "not_shown"


def test_missing_snapshots_are_not_filled():
    long = pairs_long(75, {"ai": 0.5, "blend": 1.5}, skip={10, 11, 12})
    row = by_key(verdict.evaluate(long, {}, "s"))[("blend", "temperature")]
    assert row["days"] == 72 and row["pairs"] == 72 * 24
    assert row["excluded"]["without_comparator"] == 0


def test_pairs_without_the_comparator_and_short_days_are_counted():
    long = pairs_long(40, {"ai": 0.5, "blend": 1.5})
    holes = long.filter(~((pl.col("series") == "blend") & (pl.col("snap_day") == "2026-10-26")
                          & (pl.col("valid_time").dt.hour() < 6)))  # fmt: skip
    rows = by_key(verdict.evaluate(holes, {}, "s", {"temperature_2m": {"model_a": 7}}))
    assert rows[("blend", "temperature")]["excluded"]["without_comparator"] == 6
    # 18 common hours are too few for that day's Tmax
    assert rows[("blend", "tmax")]["days"] == 39
    assert rows[("blend", "tmax")]["excluded"] == {"ai_pairs": 40, "without_comparator": 1, "too_few_hours": 0,
                                                    "run_unavailable": 0}  # fmt: skip
    assert rows[("public", "temperature")]["excluded"]["run_unavailable"] == 7
    short = pairs_long(1, {"ai": 0.5, "blend": 1.5}, hours=10)
    row = by_key(verdict.evaluate(short, {}, "s"))[("blend", "tmax")]
    assert row["days"] == 0 and row["excluded"]["too_few_hours"] == 1 and row["label"] == "not_enough_data"


def test_the_best_public_model_is_chosen_without_the_judged_days():
    """A model that is perfect in one block and poor elsewhere must not be picked for that block."""
    lucky = pairs_long(12, {"ai": 1.0, "steady": 1.2, "lucky": 3.0}, noise=0)
    perfect = (pl.col("series") == "lucky") & pl.col("snap_day").is_in(["2026-10-25", "2026-10-26", "2026-10-27", "2026-10-28"])
    lucky = lucky.with_columns(pl.when(perfect).then(pl.col("obs")).otherwise(pl.col("value")).alias("value"))
    row = by_key(verdict.evaluate(lucky, {}, "s"))[("public", "temperature")]
    assert row["chosen"] == [{"k": "steady", "n": "steady", "blocks": 3}]


def test_a_sparse_model_is_not_a_candidate():
    long = pairs_long(12, {"ai": 1.0, "full": 2.0, "sparse": 0.0})
    long = long.filter((pl.col("series") != "sparse") | (pl.col("valid_time").dt.hour() < 12))
    row = by_key(verdict.evaluate(long, {}, "s"))[("public", "temperature")]
    assert [m["k"] for m in row["chosen"]] == ["full"]


def test_holm():
    assert verdict.holm([0.01, 0.04, 0.03], m=3) == [0.03, 0.06, 0.06]
    assert verdict.holm([0.001, None], m=8) == [0.008, None]


def test_weak_days_rank_by_the_ai_error_within_the_last_30_days():
    long = pairs_long(45, {"ai": 1.0, "blend": 1.0}, noise=0)
    def set_ai(frame, day, error):
        hit = (pl.col("series") == "ai") & (pl.col("snap_day") == day)
        return frame.with_columns(pl.when(hit).then(pl.col("obs") + error).otherwise(pl.col("value")).alias("value"))
    long = set_ai(set_ai(set_ai(long, "2026-10-25", 9.0), "2026-11-30", 5.0), "2026-12-01", 0.0)
    weak = verdict.evaluate(long, {}, "s")["weak_days"]["temperature"]
    assert weak["window_days"] == 30 and len(weak["worst"]) == 5
    assert weak["worst"][0]["day"] == "2026-11-30" and weak["best"][0]["day"] == "2026-12-01"
    assert "2026-10-25" not in {r["day"] for r in weak["worst"]}  # outside the window


def _row(when: datetime, version: str, issued: datetime | None = None) -> dict:
    stamp = f"{when:%Y%m%dT%H%MZ}"
    return {"snapshot_time": f"{when:%Y-%m-%dT%H:%M:%SZ}",
            "issue_time": f"{issued or when - timedelta(hours=2):%Y-%m-%dT%H:%M:%SZ}",
            "model_version": version, "status": "ok",
            "asset": {"name": f"snap-{stamp}.tar", "tag": f"snap-{stamp}", "sha256": "abc"}}  # fmt: skip


def test_the_register_splits_v2_and_leaves_new_versions_alone():
    splits = mv.load_splits()
    before = _row(datetime(2026, 11, 1, 6, tzinfo=UTC), "meteoverdict_ai-v2", datetime(2026, 11, 1, 4, 15, tzinfo=UTC))
    after = _row(datetime(2026, 11, 1, 12, tzinfo=UTC), "meteoverdict_ai-v2", datetime(2026, 11, 1, 10, 13, tzinfo=UTC))
    later = _row(datetime(2027, 1, 1, 12, tzinfo=UTC), "meteoverdict_ai-v2.2")
    assert [mv.label(r, splits) for r in (before, after, later)] == [
        "meteoverdict_ai-v2", "meteoverdict_ai-v2@2026-11-01", "meteoverdict_ai-v2.2"]


def test_a_version_change_restarts_the_count_and_outages_are_listed(tmp_path: Path):
    """40 days of v2 across the split, one missing slot; the two parts and v2.2 are scored apart."""
    splits = mv.load_splits()
    rows, snaps = [], []
    first = datetime(2026, 10, 27, tzinfo=UTC)
    for d in range(12):
        when = first + timedelta(days=d)
        version = "meteoverdict_ai-v2.2" if d >= 10 else "meteoverdict_ai-v2"
        row = _row(when, version)
        frame = []
        for h in range(24, 48):
            for series, value in (("ai", 11.0), ("blend", 12.0), ("model_a", 13.0)):
                frame.append({"snap": when, "station_id": ST, "variable": "temperature_2m",
                              "valid_time": when + timedelta(hours=h), "series": series, "value": value,
                              "run": when - timedelta(hours=12), "avail": None})  # fmt: skip
        frame = pl.DataFrame(frame).with_columns(pl.col("value").cast(pl.Float32), pl.lit(None, pl.Datetime("us", "UTC")).alias("avail"))
        snaps.append(dp.LoadedSnap(row=row, frame=frame.select(list(ss.SCHEMA)).cast(ss.SCHEMA)))
        rows.append(row)
    rows.insert(1, {"snapshot_time": "2026-10-27T06:00:00Z", "status": "missing", "asset": None})
    obs = tmp_path / "obs"
    obs.mkdir()
    for d in range(14):
        day = first + timedelta(days=d)
        body = "".join(f"{ST},{day:%Y-%m-%d}T{h:02d}:00:00Z,10.0\n" for h in range(24))
        (obs / f"obs-{day:%Y%m%d}.csv").write_text("station_id,time,temperature_2m\n" + body)
    out = tmp_path / "out"
    dp.build_dataset(snaps, obs, [{"id": ST, "name": "Cheb"}], out, ledger=rows, splits=splits)
    doc = json.loads((out / "verdict.json").read_text())
    versions = {v["model_version"]: v for v in doc["versions"]}
    assert [v["model_version"] for v in doc["versions"]] == [
        "meteoverdict_ai-v2.2", "meteoverdict_ai-v2@2026-11-01", "meteoverdict_ai-v2"]
    # 27-31 Oct and 1 Nov 00:00 are the old model (the 1 Nov snapshot was issued before 10:13)
    assert versions["meteoverdict_ai-v2"]["snapshot_days"] == 6
    assert versions["meteoverdict_ai-v2@2026-11-01"]["snapshot_days"] == 4  # 2-5 Nov, counted from zero
    assert versions["meteoverdict_ai-v2.2"]["snapshot_days"] == 2
    old = versions["meteoverdict_ai-v2"]["outages"]
    assert old["ok"] == 6 and old["expected"] > old["ok"] and "2026-10-27T06:00:00Z" in old["missing"]
    scores = json.loads((out / "scores.json").read_text())
    assert set(scores["by_version"]) == set(versions)
    row = by_key(versions["meteoverdict_ai-v2.2"])[("blend", "temperature")]
    assert row["diff"] == -1.0 and row["label"] == "not_enough_data"
