import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle, Camera, ExternalLink, FileText, Film, Globe, Layers, Megaphone, MonitorPlay, Rss, Search, Send, ShieldCheck, ShoppingBag, Sparkles,
  TriangleAlert, Tv,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { api, ApiError, type FeedItem, type FeedTab, type Status } from "../api";
import { CategoryChips, ErrorBox, KpiTile, Loading, PageHeader, RiskPill, StateBadge, StatusBadge, TableFooter } from "../components/ui";
import { fmtDateTime, useStrings } from "../session";

const TABS: FeedTab[] = ["found", "checked", "complaints", "expert", "confirmed", "rejected", "all"];
const STATUSES: Status[] = ["violation", "review", "clean"];
const PER_OPTIONS = [20, 25, 50];

function SourceCell({ item }: { item: FeedItem }) {
  const s = useStrings();
  const kind = item.origin === "complaint" ? "complaint" : item.source_kind ?? item.source ?? "web";
  const Icon = { telegram: Send, web: Globe, rss: Rss, complaint: Megaphone, instagram: Camera, olx: ShoppingBag, tv: Tv, youtube: MonitorPlay }[kind] ?? Globe;
  const bg = {
    telegram: "bg-[#2aabee] text-white", instagram: "bg-gradient-to-br from-[#f58529] via-[#dd2a7b] to-[#8134af] text-white",
    olx: "bg-[#002f34] text-[#23e5db]", tv: "bg-violet text-white", youtube: "bg-[#ff0033] text-white", rss: "bg-[#f26522] text-white",
  }[kind] ?? "bg-slate-100 text-ink-2";
  const ch = item.channel?.replace(/^olx:/, "");
  const who = ch ? (kind === "olx" ? `OLX: ${ch}` : kind === "tv" || kind === "youtube" ? ch : `@${ch}`) : item.source_title ?? s.feed.kind[kind] ?? kind;
  return (
    <span className="flex min-w-0 items-center gap-2">
      <span className={`grid h-6 w-6 shrink-0 place-items-center rounded-full ${bg}`}>
        <Icon className="h-3.5 w-3.5" aria-hidden />
      </span>
      <span className="min-w-0">
        <span className="block truncate text-sm">{who}</span>
        {item.post_id.startsWith("demo-") && (
          <span title={s.sources.demoHint} className="text-[10px] font-semibold uppercase text-violet">{s.sources.demo}</span>
        )}
      </span>
    </span>
  );
}

/** Миниатюра: фото поста (размыто, пока AI не видел), иначе значок видео или текста. */
function Thumb({ item }: { item: FeedItem }) {
  if (item.has_photo) {
    return (
      <span className="block h-12 w-12 shrink-0 overflow-hidden rounded-lg bg-slate-100">
        <img src={api.postMediaUrl(item.post_id)} alt="" loading="lazy"
          className={`h-full w-full object-cover ${item.media_safe ? "" : "scale-110 blur-[5px]"}`} />
      </span>
    );
  }
  const Icon = item.media_kind === "video" ? Film : FileText;
  return (
    <span className="grid h-12 w-12 shrink-0 place-items-center rounded-lg bg-slate-100 text-ink-2">
      <Icon className="h-5 w-5" aria-hidden />
    </span>
  );
}

/** Пометки повтора: копия уже разобранной рекламы, тот же контакт, сколько копий собрано. */
function DupBadges({ item }: { item: FeedItem }) {
  const s = useStrings();
  return (
    <>
      {item.dup_case && (
        <Link to={`/cases/${item.dup_case.id}`}
          className="rounded-md bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-800 ring-1 ring-brand-100 hover:underline">
          ⧉ {s.feed.dupOf(item.dup_case.id)} · {s.state[item.dup_case.state]}
        </Link>
      )}
      {item.contact_case && (
        <Link to={`/cases/${item.contact_case.id}`} className="rounded-md bg-slate-100 px-2 py-0.5 text-xs text-ink hover:underline">
          🔗 {s.feed.contactOf(item.contact_case.id)}
        </Link>
      )}
      {item.copies > 0 && <span className="text-xs text-ink-2">{s.feed.copies(item.copies, item.copy_channels)}</span>}
    </>
  );
}

function Row({ item, onOpen, opening }: { item: FeedItem; onOpen: (id: string) => void; opening: boolean }) {
  const s = useStrings();
  const navigate = useNavigate();
  const checked = item.case_id !== null;
  const status = checked ? item.ai_status : item.prelim_status;
  const risk = checked ? item.risk_score : item.prelim_risk;
  const cats = checked ? item.categories : item.prelim_categories;
  const target = checked ? `/cases/${item.case_id}` : `/posts/${encodeURIComponent(item.post_id)}`;
  // клик по любому месту строки открывает пост или кейс; свои ссылки и кнопки работают как обычно,
  // выделение текста мышью не считается кликом, Ctrl/Cmd+клик — в новой вкладке
  const onClick = (e: React.MouseEvent) => {
    if ((e.target as HTMLElement).closest("a, button, input, select, textarea")) return;
    if (window.getSelection()?.toString()) return;
    if (e.metaKey || e.ctrlKey) window.open(target, "_blank");
    else navigate(target);
  };
  return (
    <tr onClick={onClick} tabIndex={0} onKeyDown={(e) => { if (e.key === "Enter") navigate(target); }}
      className="cursor-pointer border-t border-line align-middle transition-colors hover:bg-brand-50/50 focus-visible:bg-brand-50/60 focus-visible:outline-none">
      <td className="py-3 pl-4 pr-3">
        <div className="flex min-w-0 items-start gap-3">
          <Thumb item={item} />
          <div className="min-w-0 space-y-1">
            <Link to={target} className="line-clamp-2 text-sm font-medium leading-snug text-ink">{item.snippet}</Link>
            {(cats.length > 0 || item.dup_case || item.contact_case || item.copies > 0) && (
              <div className="flex flex-wrap items-center gap-1.5">
                {cats.length > 0 && <CategoryChips ids={cats.slice(0, 3)} />}
                {!checked && cats.length > 0 && <span className="text-xs text-ink-2">({s.feed.prelim})</span>}
                <DupBadges item={item} />
              </div>
            )}
          </div>
        </div>
      </td>
      <td className="max-w-44 px-3 py-3"><SourceCell item={item} /></td>
      <td className="tabular whitespace-nowrap px-3 py-3 text-sm text-ink-2">
        {fmtDateTime(item.date ?? item.collected_at)}
        {item.views ? <div className="text-xs">{s.common.views(item.views)}</div> : null}
      </td>
      <td className="px-3 py-3"><RiskPill risk={risk} /></td>
      <td className="px-3 py-3">
        <div className="flex flex-col items-start gap-1">
          {status ? <StatusBadge status={status} /> : <span className="text-ink-2">—</span>}
          {item.state && item.state !== "new" && <StateBadge state={item.state} />}
          {checked && <span className="text-xs text-ink-2">{s.card.title(item.case_id!)}</span>}
        </div>
      </td>
      <td className="py-3 pl-2 pr-4">
        <div className="flex items-center justify-end gap-1">
          {!checked && (
            <button type="button" disabled={opening} onClick={() => onOpen(item.post_id)} title={s.feed.checkAi}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-500 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-brand-600 disabled:opacity-50">
              <Sparkles className="h-3.5 w-3.5" aria-hidden />
              <span className="hidden xl:inline">{opening ? s.feed.checking : "AI"}</span>
            </button>
          )}
          {item.url && (
            <a href={item.url} target="_blank" rel="noreferrer noopener" title={s.feed.original} aria-label={s.feed.original}
              className="rounded-lg p-1.5 text-ink-2 hover:bg-slate-100 hover:text-ink">
              <ExternalLink className="h-4 w-4" aria-hidden />
            </a>
          )}
        </div>
      </td>
    </tr>
  );
}

export function FeedPage() {
  const s = useStrings();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const tab = (params.get("tab") as FeedTab) || "found";
  const sourceId = params.get("source") ? Number(params.get("source")) : null;
  const onlyAds = params.get("all") !== "1";
  const status = (params.get("status") as Status | null) || null;
  const page = Math.max(1, Number(params.get("page")) || 1);
  const per = PER_OPTIONS.includes(Number(params.get("per"))) ? Number(params.get("per")) : 25;
  const [q, setQ] = useState(params.get("q") ?? "");
  const set = (k: string, v: string) => {
    const p = new URLSearchParams(params);
    if (v) p.set(k, v);
    else p.delete(k);
    if (k !== "page") p.delete("page"); // новый фильтр — с первой страницы
    setParams(p, { replace: k !== "page" });
  };
  const goPage = (n: number) => {
    set("page", n > 1 ? String(n) : "");
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  useEffect(() => {
    const t = setTimeout(() => {
      if ((params.get("q") ?? "") !== q) set("q", q);
    }, 350);
    return () => clearTimeout(t);
  }, [q]); // set/params намеренно не в зависимостях: реагируем только на ввод

  const sources = useQuery({ queryKey: ["sources"], queryFn: api.sources });
  const feed = useQuery({
    queryKey: ["feed", tab, sourceId, params.get("q") ?? "", onlyAds, status, page, per],
    queryFn: () => api.feed({ tab, source_id: sourceId, q: params.get("q") ?? "", only_ads: onlyAds, status,
                              limit: per, offset: (page - 1) * per }),
    placeholderData: keepPreviousData,
    refetchInterval: 15_000, // сборщик работает круглосуточно — новые посты появляются сами
  });
  const [opening, setOpening] = useState<string | null>(null);
  const open = useMutation({
    mutationFn: (postId: string) => {
      setOpening(postId);
      return api.openPost(postId);
    },
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: ["feed"] });
      void qc.invalidateQueries({ queryKey: ["me"] });
      navigate(`/cases/${r.case_id}`);
    },
    onSettled: () => setOpening(null),
  });
  const limitHit = open.error instanceof ApiError && open.error.status === 429;
  const sc = feed.data?.status_counts;
  const allCount = sc ? STATUSES.reduce((n, k) => n + (sc[k] ?? 0), 0) : undefined;
  const tiles: { key: Status | null; icon: typeof Layers; tone: "blue" | "crit" | "warn" | "good"; label: string; value?: number }[] = [
    { key: null, icon: Layers, tone: "blue", label: s.feed.allPosts, value: allCount },
    { key: "violation", icon: TriangleAlert, tone: "crit", label: s.status.violation, value: sc?.violation },
    { key: "review", icon: AlertTriangle, tone: "warn", label: s.status.review, value: sc?.review },
    { key: "clean", icon: ShieldCheck, tone: "good", label: s.status.clean, value: sc?.clean },
  ];
  const field = "rounded-lg border border-line bg-white px-3 py-2 text-sm";

  return (
    <div className="space-y-4">
      <PageHeader title={s.feed.title} subtitle={s.feed.subtitle} />

      {/* плитки по статусам — они же фильтр: у кейса статус от AI-юриста, у поста без кейса — предварительная оценка */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" role="group" aria-label={s.feed.statusFilter}>
        {tiles.map((t) => (
          <KpiTile key={t.key ?? "all"} icon={t.icon} tone={t.tone} label={t.label}
            value={t.value === undefined ? "…" : t.value.toLocaleString("ru-RU")}
            active={status === t.key} onClick={() => set("status", t.key && status !== t.key ? t.key : "")} />
        ))}
      </div>

      <section className="overflow-hidden rounded-2xl border border-line bg-white shadow-[0_1px_2px_rgba(16,24,40,0.04)]">
        <div className="flex flex-wrap gap-1 border-b border-line px-3 pt-2">
          {TABS.map((t) => (
            <button key={t} type="button" onClick={() => set("tab", t === "found" ? "" : t)}
              className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${
                tab === t ? "border-brand-500 text-brand-700" : "border-transparent text-ink-2 hover:text-ink"}`}>
              {s.feed.tabs[t]}
              {feed.data && <span className="tabular ml-1.5 rounded-full bg-slate-100 px-1.5 py-0.5 text-xs text-ink-2">{feed.data.counts[t]}</span>}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2 px-4 py-3">
          <label className="relative min-w-64 flex-1">
            <span className="sr-only">{s.feed.search}</span>
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-2" aria-hidden />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={s.feed.search} className={`${field} w-full pl-9`} />
          </label>
          <select value={sourceId ?? ""} onChange={(e) => set("source", e.target.value)} aria-label={s.feed.source} className={field}>
            <option value="">{s.feed.allSources}</option>
            {sources.data?.map((src) => (
              <option key={src.id} value={src.id}>{src.title || src.target}</option>
            ))}
          </select>
          <select value={status ?? ""} onChange={(e) => set("status", e.target.value)} aria-label={s.feed.statusFilter} className={field}>
            <option value="">{s.feed.allStatuses}</option>
            {STATUSES.map((k) => <option key={k} value={k}>{s.status[k]}</option>)}
          </select>
          {tab === "found" && (
            <label className="flex items-center gap-2 px-1 text-sm">
              <input type="checkbox" checked={onlyAds} onChange={(e) => set("all", e.target.checked ? "" : "1")} />
              {s.feed.onlyAds}
            </label>
          )}
        </div>

        {limitHit && <p className="mx-4 mb-3 rounded-lg bg-warn-bg px-4 py-2 text-sm">▲ {s.feed.limit}</p>}
        {open.error && !limitHit && <div className="mx-4 mb-3"><ErrorBox error={open.error} /></div>}
        {feed.isPending && <div className="px-4 pb-4"><Loading /></div>}
        {feed.error && <div className="px-4 pb-4"><ErrorBox error={feed.error} /></div>}

        {feed.data && (
          <div className="overflow-x-auto">
            <table className={`w-full min-w-[860px] text-left ${feed.isPlaceholderData ? "opacity-60" : ""}`}>
              <thead className="bg-slate-50 text-xs font-medium uppercase tracking-wide text-ink-2">
                <tr>
                  <th className="py-2.5 pl-4 pr-3 font-medium">{s.feed.colPost}</th>
                  <th className="px-3 py-2.5 font-medium">{s.feed.colSource}</th>
                  <th className="px-3 py-2.5 font-medium">{s.feed.colDate}</th>
                  <th className="px-3 py-2.5 font-medium">{s.feed.colRisk}</th>
                  <th className="px-3 py-2.5 font-medium">{s.feed.colStatus}</th>
                  <th className="py-2.5 pl-2 pr-4"><span className="sr-only">AI</span></th>
                </tr>
              </thead>
              <tbody>
                {feed.data.items.map((it) => (
                  <Row key={it.post_id} item={it} onOpen={(id) => open.mutate(id)} opening={opening === it.post_id} />
                ))}
              </tbody>
            </table>
            {feed.data.items.length === 0 && <p className="py-10 text-center text-ink-2">{s.feed.empty}</p>}
          </div>
        )}
        {feed.data && (
          <TableFooter page={page} per={per} total={feed.data.total} onPage={goPage}
            onPer={(n) => set("per", n === 25 ? "" : String(n))} perOptions={PER_OPTIONS} />
        )}
      </section>
    </div>
  );
}
