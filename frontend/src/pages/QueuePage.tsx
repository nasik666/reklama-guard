import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api, type CaseState } from "../api";
import { CategoryChips, ErrorBox, Loading, StateBadge, StatusBadge } from "../components/ui";
import { fmtDate, useCategoryName, useSession, useStrings } from "../session";

const TABS: (CaseState | "all")[] = ["new", "expert", "confirmed", "rejected", "all"];
const PAGE = 50;
const MAX_LIMIT = 200; // предел API /cases

function MonitorBar() {
  const s = useStrings();
  const qc = useQueryClient();
  const status = useQuery({
    queryKey: ["monitor"],
    queryFn: api.monitorStatus,
    refetchInterval: (q) => (q.state.data?.running ? 1500 : 15000),
  });
  const run = useMutation({
    mutationFn: () => api.monitorRun(200),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["monitor"] }),
  });
  const running = status.data?.running || run.isPending;
  // когда прогон закончился — обновить очередь и статистику
  const [wasRunning, setWasRunning] = useState(false);
  useEffect(() => {
    if (wasRunning && !running) {
      void qc.invalidateQueries({ queryKey: ["cases"] });
      void qc.invalidateQueries({ queryKey: ["stats"] });
    }
    setWasRunning(!!running);
  }, [running, wasRunning, qc]);
  const last = status.data?.last;
  return (
    <div className="flex flex-wrap items-center gap-4 rounded-xl border border-line bg-white px-5 py-3">
      <button
        type="button"
        disabled={running}
        onClick={() => run.mutate()}
        className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-800 disabled:opacity-60"
      >
        {running ? s.queue.monitorRunning : s.queue.monitorRun}
      </button>
      {status.data && <span className="text-sm text-ink-2">{s.queue.pending(status.data.pending)}</span>}
      {last && !last.error && last.triaged !== undefined && (
        <span className="text-sm text-ink-2">{s.queue.lastRun(last.triaged, last.cases ?? 0)}</span>
      )}
      {last?.error && <span className="text-sm text-crit">{last.error}</span>}
      {run.error && <ErrorBox error={run.error} />}
    </div>
  );
}

export function QueuePage() {
  const s = useStrings();
  const { lang } = useSession();
  const name = useCategoryName();
  const [params, setParams] = useSearchParams();
  const state = params.get("state") ?? "new";
  const category = params.get("category") ?? "";
  const aiStatus = params.get("ai_status") ?? "";
  const origin = params.get("origin") ?? "";
  const [q, setQ] = useState(params.get("q") ?? "");
  const [limit, setLimit] = useState(PAGE);

  const set = (k: string, v: string) => {
    const p = new URLSearchParams(params);
    if (v) p.set(k, v);
    else p.delete(k);
    setParams(p, { replace: true });
    setLimit(PAGE);
  };
  // поиск — с задержкой, чтобы не дёргать API на каждую букву
  useEffect(() => {
    const t = setTimeout(() => {
      if ((params.get("q") ?? "") !== q) set("q", q);
    }, 350);
    return () => clearTimeout(t);
  }, [q]); // set/params намеренно не в зависимостях: реагируем только на ввод

  const cats = useQuery({ queryKey: ["categories"], queryFn: api.categories, staleTime: Infinity });
  // очередь и счётчики обновляются сами: жалобы из бота появляются без перезагрузки страницы
  const stats = useQuery({ queryKey: ["stats"], queryFn: api.stats, refetchInterval: 10_000 });
  const cases = useQuery({
    queryKey: ["cases", state, category, aiStatus, origin, params.get("q") ?? "", limit],
    queryFn: () =>
      api.cases({ state, category, ai_status: aiStatus, origin, q: params.get("q") ?? "", limit, offset: 0 }),
    placeholderData: keepPreviousData,
    refetchInterval: 10_000,
  });

  const count = (t: CaseState | "all") =>
    t === "all" ? stats.data?.cases : (stats.data?.by_state[t] ?? 0);

  return (
    <div className="space-y-4">
      <MonitorBar />

      <div className="flex flex-wrap gap-1 border-b border-line">
        {TABS.map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => set("state", t === "new" ? "" : t)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${
              state === t ? "border-brand-700 text-brand-800" : "border-transparent text-ink-2 hover:text-ink"
            }`}
          >
            {s.state[t]}
            {count(t) !== undefined && <span className="tabular ml-1.5 text-ink-2">{count(t)}</span>}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm">
          <span className="mb-1 block text-ink-2">{s.queue.category}</span>
          <select
            value={category}
            onChange={(e) => set("category", e.target.value)}
            className="rounded-lg border border-line bg-white px-2 py-1.5"
          >
            <option value="">{s.queue.allCategories}</option>
            {cats.data?.map((c) => (
              <option key={c.id} value={c.id}>
                {name(c.id)}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-ink-2">{s.queue.aiStatus}</span>
          <select
            value={aiStatus}
            onChange={(e) => set("ai_status", e.target.value)}
            className="rounded-lg border border-line bg-white px-2 py-1.5"
          >
            <option value="">{s.queue.any}</option>
            <option value="violation">{s.status.violation}</option>
            <option value="review">{s.status.review}</option>
          </select>
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-ink-2">{s.queue.origin}</span>
          <select
            value={origin}
            onChange={(e) => set("origin", e.target.value)}
            className="rounded-lg border border-line bg-white px-2 py-1.5"
          >
            <option value="">{s.queue.any}</option>
            <option value="monitoring">{s.origin.monitoring}</option>
            <option value="complaint">{s.origin.complaint}</option>
          </select>
        </label>
        <label className="min-w-64 flex-1 text-sm">
          <span className="mb-1 block text-ink-2">{s.queue.search}</span>
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="w-full rounded-lg border border-line bg-white px-3 py-1.5"
          />
        </label>
        {cases.data && <span className="pb-2 text-sm text-ink-2">{s.queue.found(cases.data.total)}</span>}
      </div>

      {cases.isPending && <Loading />}
      {cases.error && <ErrorBox error={cases.error} />}
      {cases.data && cases.data.items.length === 0 && <p className="py-8 text-center text-ink-2">{s.queue.empty}</p>}

      <ul className={`space-y-2 ${cases.isPlaceholderData ? "opacity-60" : ""}`} lang={lang === "ru" ? "ru" : "uz"}>
        {cases.data?.items.map((c) => (
          <li key={c.id}>
            <Link
              to={`/cases/${c.id}`}
              className="flex gap-4 rounded-xl border border-line bg-white p-4 hover:border-brand-500 focus-visible:border-brand-500"
            >
              <div className="w-16 shrink-0 text-center">
                <div className="tabular text-xl font-semibold">{Math.round(c.priority)}</div>
                <div className="text-[11px] text-ink-2">{s.common.priority}</div>
              </div>
              <div className="min-w-0 flex-1 space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={c.ai_status} />
                  {state === "all" && <StateBadge state={c.state} />}
                  <CategoryChips ids={c.final_categories ?? c.categories} />
                  {c.media_kind && (
                    <span className="text-sm" title={s.card.media[c.media_kind]} aria-label={s.card.media[c.media_kind]}>
                      {c.media_kind === "video" ? "🎬" : "📷"}
                    </span>
                  )}
                  {c.origin === "complaint" && (
                    <span className="rounded-md bg-violet-50 px-2 py-0.5 text-xs text-violet-900 ring-1 ring-violet-200">
                      {s.origin.complaint} · {s.common.complaints(c.complaints)}
                    </span>
                  )}
                </div>
                <p className="line-clamp-2 text-sm">{c.snippet}</p>
                <p className="text-xs text-ink-2">
                  {c.channel ? `@${c.channel}` : c.source ?? "—"} · {fmtDate(c.date ?? c.created_at)}
                  {c.views ? ` · ${s.common.views(c.views)}` : ""} · {s.card.title(c.id)}
                </p>
              </div>
              <div className="tabular shrink-0 text-right text-sm text-ink-2">
                {s.common.risk}
                <div className="text-base font-semibold text-ink">{Math.round(c.risk_score * 100)}%</div>
              </div>
            </Link>
          </li>
        ))}
      </ul>
      {cases.data && cases.data.items.length < cases.data.total && limit < MAX_LIMIT && (
        <button
          type="button"
          onClick={() => setLimit((l) => Math.min(l + PAGE, MAX_LIMIT))}
          className="mx-auto block rounded-lg border border-line bg-white px-4 py-2 text-sm hover:bg-slate-50"
        >
          {s.common.more}
        </button>
      )}
    </div>
  );
}
