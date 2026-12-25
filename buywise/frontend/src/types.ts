// These match the models in backend/app/graph/result.py and backend/app/models.py.

export type Criterion = "speed" | "weight" | "storage" | "battery" | "screen" | "memory" | "price";
export type Importance = "high" | "medium" | "low";

export interface Rule {
  attribute: string;
  op: ">=" | "<=" | "==" | "contains";
  value: string;
}

export interface Profile {
  category: "laptop" | null;
  budget_egp: number | null;
  budget_flexible: boolean;
  budget_max_egp: number | null;
  uses: string[];
  must_haves: Rule[];
  priorities: Partial<Record<Criterion, Importance>>;
  avoid: string[];
}

export interface Claim {
  text: string;
  fact_ids: string[];
}

export interface Source {
  fact_id: string;
  text: string;
  publisher: string;
  title: string;
  url: string;
  checked: string;
  section: string;
  page: number | null;
}

export type Sources = Record<string, Source>;

export interface Step {
  agent: string;
  title: string;
  details: string[];
  model: string;
  cached: boolean;
}

export interface Cell {
  text: string;
  fact_id: string | null;
}

export interface Column {
  variant_id: string;
  name: string;
  configuration: string;
  status: string;
  chosen: boolean;
  price: Cell;
  price_note: string;
  url: string;
  budget: string;
  checks: string[];
  rows: Record<string, Cell>;
  score: number | null;
  disqualified: boolean;
  strengths: Claim[];
  tradeoffs: Claim[];
}

export interface Decision {
  verdict: "buy" | "buy_alternative" | "dont_buy" | "not_enough_evidence";
  headline: string;
  variant_id: string | null;
  reasons: Claim[];
  compromise: Claim | null;
  notes: string[];
}

export interface Answer {
  kind: "question" | "declined" | "fact" | "recommendation" | "error";
  text: string;
  profile: Profile;
  decision: Decision | null;
  columns: Column[];
  claims: Claim[];
  conflicts: string[];
  gaps: string[];
  sources: Sources;
  removed: { text: string; reason: string }[];
  steps: Step[];
}

export interface SessionInfo {
  session_id: string;
  laptops: number;
  prices_checked: string;
}
