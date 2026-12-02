import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { api, ApiError, type FeedItem, type FeedTab } from "../api";
import { CategoryChips, ErrorBox, Loading, StateBadge, StatusBadge } from "../components/ui";
import { fmtDate, useStrings } from "../session";

const TABS: FeedTab[] = ["found", "checked", "complaints", "expert", "confirmed", "rejected", "all"];
const PAGE = 50;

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
        <Link to={checked ? `/cases/${item.case_id}` : postUrl} className="line-clamp-2 block text-sm hover:underline">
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
        {checked && (
          <Link to={`/cases/${item.case_id}`} className="rounded-lg border border-line bg-white px-3 py-1.5 text-sm hover:bg-slate-50">
            {s.feed.open}
          </Link>
        )}
        {!checked && (
          <div className="flex flex-col items-end gap-1.5">
            <Link to={postUrl} className="rounded-lg border border-line bg-white px-3 py-1.5 text-sm hover:bg-slate-50">
              {s.feed.view}
            </Link>
            <button type="button" disabled={opening} onClick={() => onOpen(item.post_id)}
              className="rounded-lg bg-brand-700 px-3 py-1.5 text-sm font-semibold text-white hover:bg-brand-800 disabled:opacity-50">
              {opening ? s.feed.checking : s.feed.checkAi}
            </button>
          </div>
        )}
      </div>
    </>
  );
  // строка — не ссылка целиком: внутри есть свои ссылки (оригинал, кейс-копия), а <a> в <a> — недопустимый HTML
  return <div className="flex gap-4 rounded-xl border border-line bg-white p-4 hover:border-brand-500">{body}</div>;
}

export function FeedPage() {
  const s = useStrings();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const tab = (params.get("tab") as FeedTab) || "found";
  const sourceId = params.get("source") ? Number(params.get("source")) : null;
  const onlyAds = params.get("all") !== "1";
  const [q, setQ] = useState(params.get("q") ?? "");
  const [limit, setLimit] = useState(PAGE);
  const set = (k: string, v: string) => {
    const p = new URLSearchParams(params);
    if (v) p.set(k, v);
    else p.delete(k);
    setParams(p, { replace: true });
    setLimit(PAGE);
  };
  useEffect(() => {
    const t = setTimeout(() => {
      if ((params.get("q") ?? "") !== q) set("q", q);
    }, 350);
    return () => clearTimeout(t);
  }, [q]); // set/params намеренно не в зависимостях: реагируем только на ввод

  const sources = useQuery({ queryKey: ["sources"], queryFn: api.sources });
  const feed = useQuery({
    queryKey: ["feed", tab, sourceId, params.get("q") ?? "", onlyAds, limit],
    queryFn: () => api.feed({ tab, source_id: sourceId, q: params.get("q") ?? "", only_ads: onlyAds, limit }),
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
        {feed.data && <span className="pb-2 text-sm text-ink-2">{s.feed.found(feed.data.total)}</span>}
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
      {feed.data && feed.data.items.length < feed.data.total && limit < 200 && (
        <button type="button" onClick={() => setLimit((l) => Math.min(l + PAGE, 200))}
          className="mx-auto block rounded-lg border border-line bg-white px-4 py-2 text-sm hover:bg-slate-50">
          {s.common.more}
        </button>
      )}
    </div>
  );
}
