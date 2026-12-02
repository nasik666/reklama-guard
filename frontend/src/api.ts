// Типы и вызовы FastAPI (apps/api.py). Vite проксирует /api -> http://localhost:8000.

export type Status = "violation" | "review" | "clean";
export type CaseState = "new" | "confirmed" | "rejected" | "expert";
export type Layer = "rules" | "ml" | "llm";

export interface Evidence {
  source: Layer;
  quote: string;
  start: number | null;
  end: number | null;
  in_text: "original" | "normalized";
  note: string | null;
}

export interface Violation {
  category: string;
  name_ru: string;
  articles: number[];
  status: Status;
  confidence: number;
  layer_scores: Partial<Record<Layer, number>>;
  evidence: Evidence[];
  explanation: string | null;
}

export interface AnalysisResult {
  text: string;
  normalized_text: string;
  lang: string;
  status: Status;
  risk_score: number;
  violations: Violation[];
  summary: string | null;
  layers_used: Layer[];
  errors: Record<string, string>;
  latency_ms: number;
  is_ad: boolean | null;
  own_seller_page: boolean | null;
  sensitive_content?: boolean | null;
  llm_model: string | null;
}

export interface CaseRow {
  id: number;
  post_id: string;
  state: CaseState;
  ai_status: "violation" | "review";
  risk_score: number;
  priority: number;
  categories: string[];
  final_categories: string[] | null;
  top_category: string | null;
  origin: "monitoring" | "complaint";
  complaints: number;
  decided_by: string | null;
  decision_note: string | null;
  decided_at: string | null;
  created_at: string;
  channel?: string | null;
  url?: string | null;
  date?: string | null;
  views?: number | null;
  source?: string | null;
  snippet?: string;
  media_kind?: "image" | "video" | null;
}

export interface Post {
  id: string;
  source: string | null;
  channel: string | null;
  url: string | null;
  text: string;
  date: string | null;
  views: number | null;
  has_photo: number;
  photo_path: string | null;
  media_kind: "image" | "video" | null;
}

export interface Related {
  post_id: string;
  channel: string | null;
  url: string | null;
  date: string | null;
  case_id: number | null;
  state?: CaseState | null;
  top_category?: string | null;
}

export interface EntityWithRelated {
  kind: "phone" | "telegram" | "instagram" | "domain";
  value: string;
  raw: string;
  related: Related[];
}

export interface WarningDraft {
  id: number;
  lang: "uz" | "ru";
  text: string;
  model: string | null;
  created_by: string | null;
  created_at: string;
}

export interface AuditEntry {
  id: number;
  ts: string;
  actor: string | null;
  action: string;
  details: Record<string, unknown> | null;
}

export interface CaseCard {
  case: CaseRow;
  post: Post;
  analysis: AnalysisResult | null;
  analysis_meta: { stage: string; llm_model: string | null; law_version: string; created_at: string } | null;
  entities: EntityWithRelated[];
  same_text: Related[];
  warnings: WarningDraft[];
  audit: AuditEntry[];
}

export interface Category {
  id: string;
  name_ru: string;
  name_uz: string;
  articles: number[];
  description: string;
  fine_brv: number;
}

export interface Stats {
  posts: number;
  channels: number;
  analyzed: number;
  not_ads: number;
  cases: number;
  by_state: Partial<Record<CaseState, number>>;
  by_ai_status: Partial<Record<"violation" | "review", number>>;
  by_category: Record<string, number>;
  by_channel: { channel: string | null; posts: number; cases: number; confirmed: number | null }[];
  by_day: { day: string; posts: number; cases: number }[];
  inspector_precision: number | null;
  decided: number;
}

export interface LinkRow {
  kind: EntityWithRelated["kind"];
  value: string;
  channels: number;
  posts: number;
  cases: number;
  channel_list: string[];
}

export interface LinkPost {
  post_id: string;
  channel: string | null;
  url: string | null;
  date: string | null;
  views: number | null;
  snippet: string;
  case_id: number | null;
  state: CaseState | null;
  ai_status: string | null;
  top_category: string | null;
}

export interface MonitorStatus {
  running: boolean;
  started_at: number | null;
  pending: number;
  last: { triaged?: number; full?: number; cases?: number; not_ads?: number; errors?: string[]; error?: string } | null;
}

export interface Health {
  ok: boolean;
  ml: boolean;
  llm: boolean;
  llm_model: string | null;
  triage_model: string | null;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body !== undefined && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const res = await fetch(`/api${path}`, { ...init, headers });
  const body: unknown = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = body && typeof body === "object" && "detail" in body ? String((body as { detail: unknown }).detail) : "";
    throw new ApiError(res.status, detail || res.statusText);
  }
  return body as T;
}

const qs = (params: Record<string, string | number | undefined | null>) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const api = {
  health: () => request<Health>("/health"),
  categories: () => request<Category[]>("/categories"),
  stats: () => request<Stats>("/stats"),
  cases: (f: { state?: string; category?: string; ai_status?: string; origin?: string; q?: string; limit?: number; offset?: number }) =>
    request<{ total: number; items: CaseRow[] }>(`/cases${qs(f)}`),
  case: (id: number) => request<CaseCard>(`/cases/${id}`),
  mediaUrl: (id: number) => `/api/cases/${id}/media`,
  decide: (id: number, body: { action: string; inspector: string; note?: string; categories?: string[] }) =>
    request<CaseRow>(`/cases/${id}/decision`, { method: "POST", body: JSON.stringify(body) }),
  deleteCase: (id: number, body: { inspector: string; reason: string }) =>
    request<{ deleted: number }>(`/cases/${id}`, { method: "DELETE", body: JSON.stringify(body) }),
  warning: (id: number, body: { lang: "uz" | "ru"; inspector: string }) =>
    request<{ id: number; lang: string; text: string; model: string }>(`/cases/${id}/warning`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  links: () => request<LinkRow[]>("/links"),
  link: (kind: string, value: string) => request<LinkPost[]>(`/links/${kind}/${encodeURIComponent(value)}`),
  monitorStatus: () => request<MonitorStatus>("/monitor/status"),
  monitorRun: (limit = 100) => request<{ started: boolean; pending: number }>(`/monitor/run${qs({ limit })}`, { method: "POST" }),
  analyze: (text: string, use_llm: boolean) =>
    request<AnalysisResult>("/analyze", { method: "POST", body: JSON.stringify({ text, use_llm, source: "self_check" }) }),
  analyzeImage: (file: File, text: string, use_llm: boolean) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("text", text);
    fd.append("use_llm", String(use_llm));
    fd.append("source", "self_check");
    return request<AnalysisResult>("/analyze/image", { method: "POST", body: fd });
  },
};
