export type Station = {
  id: string;
  name: string;
  lat: number;
  lon: number;
  elev: number;
};

export type CatalogSnap = {
  id: string;
  tag: string;
  time: string;
  issue_time: string | null;
  model_version: string;
  sha256: string;
  file: string;
  file_sha256: string;
  file_bytes: number;
  raw_bytes: number;
  chart_hours: number;
  /** Distinct hours in D+0 with a temperature observation at any station. Window length is d0_window_hours (24). */
  d0_obs_hours?: number;
  d0_window_hours?: number;
};

export type VersionMeta = {
  model_version: string;
  snapshots: number;
  first: string | null;
  last: string | null;
  key: "not_enough_data" | "preliminary" | "recorded_60";
  days: number;
  text: string;
};

export type ObsDay = { day: string; quality: "final" | "provisional"; source: string };

export type Catalog = {
  version: number;
  kind: string;
  generated: string;
  product: string;
  host: string;
  variables: string[];
  variable_labels: Record<string, string>;
  chart_variables: string[];
  primary: string[];
  units: Record<string, string>;
  names: Record<string, string>;
  leads: number[];
  thresholds: { min_pairs: number; keep_fraction: number; scale: number; enc: string };
  stations: Station[];
  versions: VersionMeta[];
  snapshots: CatalogSnap[];
  obs_days: ObsDay[];
  withdrawn_skipped: string[];
  provenance: {
    rules: string;
    thresholds: { note: string; min_pairs: number; keep_fraction: number };
    obs: { rule: string; files?: string[] };
    ledger?: {
      chain_head?: string;
      ok_scored?: number;
      missing?: number;
      withdrawn?: number;
      first?: string;
      last?: string;
      rows?: number;
    };
    chart?: { note: string };
  };
};

export type Excluded = {
  k: string;
  name?: string;
  pairs: number;
  coverage: number;
  reason: string;
  intersection?: number;
};

export type LeadScore = {
  n: number;
  ai_pairs: number;
  floor: number;
  snaps: number;
  stations: number;
  series: string[];
  mae: number[];
  bias: number[];
  rmse: number[];
  excluded: Excluded[];
  dropped_run_unavailable: Record<string, number>;
  short: boolean;
  /** Distinct (release, hour) observations in this lead, over releases that forecast it. */
  obs_slots?: number;
  /** model releases × 24 h. Coverage is obs_slots / obs_window. */
  obs_window?: number;
  obs_coverage?: number;
};

export type OverallScore = {
  leads_used: number[];
  series: string[];
  mae: number[];
  bias: number[];
  rmse: number[];
  n_by_lead: Record<string, number>;
  leads_for: Record<string, number[]>;
};

export type DayBlock = { series: string[]; n: number[]; mae: (number | null)[][] };
export type StationBlock = { series: string[]; ids: string[]; n: number[]; mae: (number | null)[][] };

export type VariableScore = {
  leads: Record<string, LeadScore>;
  overall: OverallScore;
  by_day: { days: string[]; leads: Record<string, DayBlock> };
  by_station: Record<string, StationBlock>;
};

export type Scores = {
  version: number;
  generated: string;
  by_version: Record<string, Record<string, VariableScore>>;
};

export type SnapFile = {
  id: string;
  snapshot_time: string;
  issue_time: string | null;
  model_version: string;
  sha256: string;
  lead0: number;
  hours: number;
  scale: number;
  enc: string;
  stations: string[];
  series: string[];
  v: Record<string, { obs: string; s: string[] }>;
};

export type LeadPick = number | "all";

export type Metric = "tmax" | "tmin" | "temperature" | "wind";
export type Hypothesis = "blend" | "public";
export type VerdictLabel = "not_enough_data" | "preliminary" | "works" | "lower_error" | "higher_error" | "not_shown";

export type TestRow = {
  hypothesis: Hypothesis;
  metric: Metric;
  label: VerdictLabel;
  days: number;
  pairs: number;
  ai_mae?: number;
  comp_mae?: number;
  diff?: number;
  ci4?: [number, number] | null;
  ci14?: [number, number] | null;
  p?: number | null;
  p_holm?: number | null;
  months?: { month: string; days: number; diff: number }[];
  chosen?: { k: string; blocks: number }[];
  hindsight?: { k: string; diff: number; ci4: [number, number] | null };
  excluded: { ai_pairs: number; without_comparator: number; too_few_hours: number; run_unavailable: number };
};

export type WeakDay = { day: string; ai_mae: number; blend_mae: number };

export type VerdictVersion = {
  model_version: string;
  snapshot_days: number;
  obs_days: { total: number; provisional: number };
  outages: { expected: number; ok: number; missing: string[]; withdrawn: string[] };
  tests: TestRow[];
  weak_days: Partial<Record<Metric, { window_days: number; best: WeakDay[]; worst: WeakDay[] }>>;
};

export type VerdictDoc = { version: number; versions: VerdictVersion[] };
