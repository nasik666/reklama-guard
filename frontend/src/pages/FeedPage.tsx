import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { api, ApiError, type FeedItem, type FeedTab, type Status } from "../api";
import { CategoryChips, ErrorBox, Loading, StateBadge, StatusBadge } from "../components/ui";
import { fmtDate, useStrings } from "../session";

const TABS: FeedTab[] = ["found", "checked", "complaints", "expert", "confirmed", "rejected", "all"];
const PAGE = 25; // постов на страницу
const STATUSES: Status[] = ["violation", "review", "clean"];
// кнопки фильтра: одна форма для всех; значок + подпись + число внутри, выбранная — в цвете своего статуса
const CHIP = "inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm ring-1 transition-colors";
const STATUS_CHIP: Record<Status, { mark: string; icon: string; on: string }> = {
  violation: { mark: "●", icon: "text-crit", on: "bg-crit-bg ring-crit/60" },
  review: { mark: "▲", icon: "text-[#9a6a00]", on: "bg-warn-bg ring-warn" },
  clean: { mark: "✓", icon: "text-good-text", on: "bg-good-bg ring-good/60" },
};

/** Номера страниц: 1 … 4 5 [6] 7 8 … 22 */
function pageList(cur: number, last: number): (number | "…")[] {
  const out: (number | "…")[] = [];
  for (let p = 1; p <= last; p++) {
    if (p === 1 || p === last || Math.abs(p - cur) <= 2) out.push(p);
    else if (out[out.length - 1] !== "…") out.push("…");
  }
  return out;
}

function Pager({ page, pages, onPage }: { page: number; pages: number; onPage: (p: number) => void }) {
  const s = useStrings();
  if (pages <= 1) return null;
  const btn = "min-w-9 rounded-lg border px-2.5 py-1.5 text-sm tabular disabled:opacity-40";
  return (
    <nav aria-label={s.feed.pages} className="flex flex-wrap items-center justify-center gap-1.5 pt-2">
      <button type="button" className={`${btn} border-line bg-white hover:bg-slate-50`} disabled={page <= 1} onClick={() => onPage(page - 1)}
        aria-label={s.feed.prev}>‹</button>
      {pageList(page, pages).map((p, i) =>
        p === "…" ? (
          <span key={`gap${i}`} className="px-1 text-ink-2">…</span>
        ) : (
          <button key={p} type="button" onClick={() => onPage(p)} aria-current={p === page ? "page" : undefined}
            className={`${btn} ${p === page ? "border-brand-700 bg-brand-700 font-semibold text-white" : "border-line bg-white hover:bg-slate-50"}`}>
            {p}
          </button>
        ),
      )}
      <button type="button" className={`${btn} border-line bg-white hover:bg-slate-50`} disabled={page >= pages} onClick={() => onPage(page + 1)}
        aria-label={s.feed.next}>›</button>
    </nav>
  );
}

function SourceBadge({ item }: { item: FeedItem }) {
  const s = useStrings();
  const kind = item.origin === "complaint" ? "complaint" : item.source_kind ?? item.source ?? "web";
  const icon = { telegram: "✈", web: "🌐", rss: "📰", complaint: "📣" }[kind] ?? "•";
  const who = item.channel ? `@${item.channel}` : item.source_title ?? "";
  return (
    <span className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-0.5 text-xs text-ink">
      <span aria-hidden>{icon}</span>
      {s.feed.kind[kind] ?? kind}
      {who && <span className="text-ink-2">· {who}</span>}
    </span>
  );
}

/** Пометки повтора: копия уже разобранной рекламы, тот же контакт, сколько копий собрано. */
function DupBadges({ item, links }: { item: FeedItem; links: boolean }) {
  const s = useStrings();
  const badge = (to: string, cls: string, text: string) =>
    links ? (
      <Link to={to} className={`${cls} hover:underline`}>{text}</Link>
    ) : (
      <span className={cls}>{text}</span>
    );
  return (
    <>
      {item.dup_case &&
        badge(`/cases/${item.dup_case.id}`, "rounded-md bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-800 ring-1 ring-brand-100",
          `⧉ ${s.feed.dupOf(item.dup_case.id)} · ${s.state[item.dup_case.state]}`)}
      {item.contact_case &&
        badge(`/cases/${item.contact_case.id}`, "rounded-md bg-slate-100 px-2 py-0.5 text-xs text-ink",
          `🔗 ${s.feed.contactOf(item.contact_case.id)}`)}
      {item.copies > 0 && <span className="text-xs text-ink-2">{s.feed.copies(item.copies, item.copy_channels)}</span>}
    </>
  );
}

function Row({ item, onOpen, opening }: { item: FeedItem; onOpen: (id: string) => void; opening: boolean }) {
  const s = useStrings();
  const checked = item.case_id !== null;
  const status = checked ? item.ai_status : item.prelim_status;
  const risk = checked ? item.risk_score : item.prelim_risk;
  const cats = checked ? item.categories : item.prelim_categories;
  const postUrl = `/posts/${encodeURIComponent(item.post_id)}`;
  const target = checked ? `/cases/${item.case_id}` : postUrl;
  const navigate = useNavigate();
  // клик по любому месту карточки открывает пост или кейс; свои ссылки и кнопки внутри работают как обычно,
  // выделение текста мышью не считается кликом, Ctrl/Cmd+клик — в новой вкладке
  const onCardClick = (e: React.MouseEvent) => {
    if ((e.target as HTMLElement).closest("a, button, input, select, textarea")) return;
    if (window.getSelection()?.toString()) return;
    if (e.metaKey || e.ctrlKey) window.open(target, "_blank");
    else navigate(target);
  };
  const body = (
    <>
      <div className="min-w-0 flex-1 space-y-1.5">
        <div className="flex flex-wrap items-center gap-2">
          <SourceBadge item={item} />
          {status && status !== "clean" && <StatusBadge status={status} />}
          {checked && item.ai_status === "clean" && <StatusBadge status="clean" />}
          {item.state && item.state !== "new" && <StateBadge state={item.state} />}
          {item.media_kind && <span title={item.media_kind}>{item.media_kind === "video" ? "🎬" : "📷"}</span>}
          {cats.length > 0 && <CategoryChips ids={cats} />}
          {!checked && cats.length > 0 && <span className="text-xs text-ink-2">({s.feed.prelim})</span>}
        </div>
        {(item.dup_case || item.contact_case || item.copies > 0) && (
          <div className="flex flex-wrap items-center gap-2">
            <DupBadges item={item} links />
          </div>
        )}
        <Link to={target} className="line-clamp-2 block text-sm">
          {item.snippet}
        </Link>
        <p className="text-xs text-ink-2">
          {fmtDate(item.date ?? item.collected_at)}
          {item.views ? ` · ${s.common.views(item.views)}` : ""}
          {item.case_id ? ` · ${s.card.title(item.case_id)}` : ""}
          {item.url && (
            <>
              {" · "}
              <a href={item.url} target="_blank" rel="noreferrer noopener" className="text-brand-800 hover:underline">
                {s.common.openOriginal} ↗
              </a>
            </>
          )}
        </p>
      </div>
      <div className="flex shrink-0 flex-col items-end justify-between gap-2">
        {risk !== null && (
          <div className="tabular text-right text-sm text-ink-2">
            {s.common.risk}
            <div className="text-base font-semibold text-ink">{Math.round((risk ?? 0) * 100)}%</div>
          </div>
        )}
        {!checked && (
          <button type="button" disabled={opening} onClick={() => onOpen(item.post_id)}
            className="rounded-lg bg-brand-700 px-3 py-1.5 text-sm font-semibold text-white hover:bg-brand-800 disabled:opacity-50">
            {opening ? s.feed.checking : s.feed.checkAi}
          </button>
        )}
      </div>
    </>
  );
  // строка — не ссылка целиком: внутри есть свои ссылки (оригинал, кейс-копия), а <a> в <a> — недопустимый HTML
  return (
    <div onClick={onCardClick}
      className="flex cursor-pointer gap-4 rounded-xl border border-line bg-white p-4 transition-colors hover:border-brand-500 hover:bg-brand-50/40">
      {body}
    </div>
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
    queryKey: ["feed", tab, sourceId, params.get("q") ?? "", onlyAds, status, page],
    queryFn: () => api.feed({ tab, source_id: sourceId, q: params.get("q") ?? "", only_ads: onlyAds, status,
                              limit: PAGE, offset: (page - 1) * PAGE }),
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

  return (
    <div className="space-y-4">
      <p className="text-sm text-ink-2">{s.feed.hint}</p>
      <div className="flex flex-wrap gap-1 border-b border-line">
        {TABS.map((t) => (
          <button key={t} type="button" onClick={() => set("tab", t === "found" ? "" : t)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${
              tab === t ? "border-brand-700 text-brand-800" : "border-transparent text-ink-2 hover:text-ink"}`}>
            {s.feed.tabs[t]}
            {feed.data && <span className="tabular ml-1.5 text-ink-2">{feed.data.counts[t]}</span>}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm">
          <span className="mb-1 block text-ink-2">{s.feed.source}</span>
          <select value={sourceId ?? ""} onChange={(e) => set("source", e.target.value)}
            className="rounded-lg border border-line bg-white px-2 py-1.5">
            <option value="">{s.feed.allSources}</option>
            {sources.data?.map((src) => (
              <option key={src.id} value={src.id}>{src.title || src.target}</option>
            ))}
          </select>
        </label>
        <label className="min-w-64 flex-1 text-sm">
          <span className="mb-1 block text-ink-2">{s.feed.search}</span>
          <input value={q} onChange={(e) => setQ(e.target.value)} className="w-full rounded-lg border border-line bg-white px-3 py-1.5" />
        </label>
        {tab === "found" && (
          <label className="flex items-center gap-2 pb-2 text-sm">
            <input type="checkbox" checked={onlyAds} onChange={(e) => set("all", e.target.checked ? "" : "1")} />
            {s.feed.onlyAds}
          </label>
        )}
      </div>

      {/* фильтр по статусу: у кейса — вывод AI-юриста, у поста без кейса — предварительная оценка */}
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label={s.feed.statusFilter}>
        <button type="button" onClick={() => set("status", "")} aria-pressed={!status}
          className={`${CHIP} ${!status ? "bg-ink font-medium text-white ring-ink" : "bg-white text-ink ring-line hover:bg-slate-50"}`}>
          {s.feed.allStatuses}
          {feed.data && <span className="tabular opacity-70">
            {STATUSES.reduce((n, k) => n + (feed.data.status_counts?.[k] ?? 0), 0)}</span>}
        </button>
        {STATUSES.map((k) => {
          const st = STATUS_CHIP[k];
          const on = status === k;
          return (
            <button key={k} type="button" onClick={() => set("status", on ? "" : k)} aria-pressed={on}
              className={`${CHIP} text-ink ${on ? `${st.on} font-medium ring-2` : "bg-white ring-line hover:bg-slate-50"}`}>
              <span aria-hidden className={st.icon}>{st.mark}</span>
              {s.status[k]}
              {feed.data && <span className="tabular text-ink-2">{feed.data.status_counts?.[k] ?? 0}</span>}
            </button>
          );
        })}
        {feed.data && (
          <span className="ml-auto text-sm text-ink-2">
            {feed.data.total > 0
              ? s.feed.shown((page - 1) * PAGE + 1, Math.min(page * PAGE, feed.data.total), feed.data.total)
              : s.feed.found(0)}
          </span>
        )}
      </div>

      {limitHit && <p className="rounded-lg bg-warn-bg px-4 py-2 text-sm">▲ {s.feed.limit}</p>}
      {open.error && !limitHit && <ErrorBox error={open.error} />}
      {feed.isPending && <Loading />}
      {feed.error && <ErrorBox error={feed.error} />}
      {feed.data && feed.data.items.length === 0 && <p className="py-8 text-center text-ink-2">{s.feed.empty}</p>}

      <ul className={`space-y-2 ${feed.isPlaceholderData ? "opacity-60" : ""}`}>
        {feed.data?.items.map((it) => (
          <li key={it.post_id}>
            <Row item={it} onOpen={(id) => open.mutate(id)} opening={opening === it.post_id} />
          </li>
        ))}
      </ul>
      {feed.data && <Pager page={page} pages={Math.ceil(feed.data.total / PAGE)} onPage={goPage} />}
    </div>
  );
}
