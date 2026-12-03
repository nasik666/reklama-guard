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
  analysis_id: number | null;
  post_id: string;
  state: CaseState;
  ai_status: Status;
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
  has_video: boolean; // видео поста скачано отдельно от фото (Telegram)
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

export interface Funnel {
  collected: number;
  ad_like: number;
  untouched: number; // похоже на рекламу, AI ещё не смотрел
  reviewed: number; // разобрано AI-юристом (= кейсы)
  waiting: number; // ждут решения инспектора
  decided: number; // подтверждено + отклонено + на экспертизе
  confirmed: number;
  rejected: number;
  expert: number;
}

export interface ChannelStat {
  channel: string | null;
  source_id: number | null;
  posts: number;
  ad_like: number;
  reviewed: number;
  waiting: number;
  decided: number;
  confirmed: number;
}

export interface Stats {
  posts: number;
  channels: number;
  cases: number;
  funnel: Funnel;
  status_breakdown: Record<"violation" | "review" | "clean" | "not_ad", number>;
  demo?: { posts: number; by_source: Record<string, number> }; // демо-посты: в цифры не входят
  ai_cost: { measured: number; avg_usd: number | null; total_usd: number };
  by_state: Partial<Record<CaseState, number>>;
  by_ai_status: Partial<Record<"violation" | "review", number>>;
  by_category: Record<string, number>;
  by_channel: ChannelStat[];
  by_day: { day: string; posts: number; ads: number; cases: number }[];
  inspector_precision: number | null;
  decided: number;
  sources: number;
  ai_used_today: number;
  ai_daily_limit: number;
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

export interface Health {
  ok: boolean;
  ml: boolean;
  llm: boolean;
  llm_model: string | null;
  triage_model: string | null;
  instagram_api: boolean; // официальный API Meta подключён (иначе Instagram — демо-данные)
  demo_sources: boolean;
}

export interface TvSpot { start: string; seconds: number; lufs: number | null; title: string | null; post_id: string | null }
export interface TvBreak {
  start: string; end: string; seconds: number; spots: TvSpot[]; program: string | null; program_lufs: number | null;
  ad_lufs: number | null; delta_lu: number | null; too_loud: boolean; short_program: boolean;
}
export interface TvViolation { kind: "hour_share" | "day_share" | "loudness" | "short_program"; article: number; hour?: number; start?: string; value: number; limit: number }
export interface TvReport {
  day: string; days: string[]; demo: boolean; source: { id: number; title: string };
  hours: { hour: number; ad_seconds: number; air_seconds: number; share: number }[];
  ad_seconds: number; air_seconds: number; day_share: number; breaks: TvBreak[]; violations: TvViolation[];
  limits: { hour: number; day: number; loudness_lu: number; min_program_min: number };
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

export type Role = "chief" | "inspector";

export interface Me {
  id: number;
  username: string;
  full_name: string;
  role: Role;
  ai_used_today: number;
  ai_daily_limit: number;
}

export interface User {
  id: number;
  username: string;
  full_name: string;
  role: Role;
  active: number;
  created_at: string;
}

export type SourceKind = "telegram" | "web" | "rss" | "instagram" | "olx" | "tv" | "youtube";

export interface Source {
  id: number;
  kind: SourceKind;
  target: string;
  title: string | null;
  interval_min: number;
  active: number;
  last_run_at: string | null;
  last_status: string | null;
  items_total: number;
  posts: number;
  ad_like: number;
}

export type FeedTab = "found" | "checked" | "complaints" | "expert" | "confirmed" | "rejected" | "all";

export interface FeedItem {
  post_id: string;
  source: string | null;
  source_kind: Source["kind"] | null;
  source_title: string | null;
  channel: string | null;
  url: string | null;
  date: string | null;
  views: number | null;
  ad_score: number;
  collected_at: string;
  snippet: string;
  media_kind: "image" | "video" | null;
  prelim_status: Status | null;
  prelim_risk: number | null;
  prelim_categories: string[];
  case_id: number | null;
  state: CaseState | null;
  ai_status: Status | null;
  risk_score: number | null;
  categories: string[];
  origin: "monitoring" | "complaint" | null;
  complaints: number | null;
  has_photo: boolean;
  media_safe: boolean; // AI-юрист видел медиа и не пометил чувствительным — миниатюра без размытия
  copies: number; // сколько ещё раз эта реклама собрана (копии текста)
  copy_channels: number;
  dup_case: CaseRef | null; // разобранный кейс среди копий этой рекламы
  contact_case: (CaseRef & { kind: EntityWithRelated["kind"]; value: string }) | null; // кейс с тем же контактом
}

export interface CaseRef {
  id: number;
  state: CaseState;
  ai_status: Status | null;
}

/** Пост из ленты без AI-разбора. */
export interface PostView {
  post: {
    id: string;
    source: string | null;
    channel: string | null;
    url: string | null;
    text: string;
    date: string | null;
    views: number | null;
    ad_score: number;
    media_kind: "image" | "video" | null;
    has_video: boolean;
    links: string[];
  };
  prelim: AnalysisResult | null;
  case: CaseRef | null;
  copy_posts: { post_id: string; channel: string | null; url: string | null; date: string | null; case_id: number | null; state: CaseState | null }[];
  entities: { kind: EntityWithRelated["kind"]; value: string; raw: string; elsewhere: number }[];
  copies: number;
  copy_channels: number;
  dup_case: CaseRef | null;
  contact_case: (CaseRef & { kind: EntityWithRelated["kind"]; value: string }) | null;
}

export interface Feed {
  total: number;
  items: FeedItem[];
  counts: Record<FeedTab, number>;
  status_counts: Record<Status, number>; // по статусам во вкладке (без фильтра статуса)
}

export const api = {
  me: () => request<Me>("/auth/me"),
  login: (username: string, password: string) =>
    request<Me>("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
  logout: () => request<{ ok: boolean }>("/auth/logout", { method: "POST" }),
  health: () => request<Health>("/health"),
  categories: () => request<Category[]>("/categories"),
  stats: () => request<Stats & { sources: number; ai_used_today: number; ai_daily_limit: number }>("/stats"),
  feed: (f: { tab: FeedTab; source_id?: number | null; q?: string; only_ads?: boolean; status?: Status | null; limit?: number; offset?: number }) =>
    request<Feed>(`/feed${qs({ ...f, only_ads: f.only_ads === undefined ? undefined : String(f.only_ads) })}`),
  post: (postId: string) => request<PostView>(`/posts/${encodeURIComponent(postId)}`),
  postMediaUrl: (postId: string, kind: "main" | "video" = "main") =>
    `/api/posts/${encodeURIComponent(postId)}/media${kind === "video" ? "?kind=video" : ""}`,
  openPost: (postId: string) => request<{ case_id: number }>(`/feed/${encodeURIComponent(postId)}/open`, { method: "POST" }),
  case: (id: number) => request<CaseCard>(`/cases/${id}`),
  mediaUrl: (id: number, kind: "main" | "video" = "main") => `/api/cases/${id}/media${kind === "video" ? "?kind=video" : ""}`,
  decide: (id: number, body: { action: string; note?: string; categories?: string[] }) =>
    request<CaseRow>(`/cases/${id}/decision`, { method: "POST", body: JSON.stringify(body) }),
  deleteCase: (id: number, reason: string) =>
    request<{ deleted: number }>(`/cases/${id}`, { method: "DELETE", body: JSON.stringify({ reason }) }),
  warning: (id: number, lang: "uz" | "ru") =>
    request<{ id: number; lang: string; text: string; model: string }>(`/cases/${id}/warning`, {
      method: "POST",
      body: JSON.stringify({ lang }),
    }),
  links: () => request<LinkRow[]>("/links"),
  link: (kind: string, value: string) => request<LinkPost[]>(`/links/${kind}/${encodeURIComponent(value)}`),
  sources: () => request<Source[]>("/sources"),
  addSource: (body: { kind: string; target: string; title?: string; interval_min: number }) =>
    request<Source>("/sources", { method: "POST", body: JSON.stringify(body) }),
  updateSource: (id: number, body: { active?: boolean; interval_min?: number }) =>
    request<Source>(`/sources/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteSource: (id: number) => request<{ deleted: number }>(`/sources/${id}`, { method: "DELETE" }),
  runSource: (id: number) => request<{ added: number; status: string }>(`/sources/${id}/run`, { method: "POST" }),
  importSource: (id: number, items: unknown[]) =>
    request<{ added: number }>(`/sources/${id}/import`, { method: "POST", body: JSON.stringify(items) }),
  tvReport: (sourceId: number, day?: string) => request<TvReport>(`/tv/report${qs({ source_id: sourceId, day })}`),
  translation: (caseId: number, lang: "uz" | "ru") =>
    request<{ summary: string; explanations: Record<string, string>; model: string; cached: boolean }>(
      `/cases/${caseId}/translation${qs({ lang })}`),
  users: () => request<User[]>("/users"),
  addUser: (body: { username: string; full_name: string; role: Role; password: string }) =>
    request<User>("/users", { method: "POST", body: JSON.stringify(body) }),
  updateUser: (id: number, body: { active?: boolean; role?: Role; password?: string }) =>
    request<User>(`/users/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
};
