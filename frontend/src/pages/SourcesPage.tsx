import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Camera, Globe, MonitorPlay, Pause, Play, Plus, RefreshCw, Rss, Search, Send, ShoppingBag, Trash2, Tv, Upload, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { api, type Source, type SourceKind } from "../api";
import { Card, ErrorBox, Loading, PageHeader, TableFooter } from "../components/ui";
import { fmtDateTime, useIsChief, useStrings } from "../session";

const KIND_ICON = { telegram: Send, web: Globe, rss: Rss, instagram: Camera, olx: ShoppingBag, tv: Tv, youtube: MonitorPlay } as const;
const KINDS: SourceKind[] = ["telegram", "youtube", "rss", "instagram", "olx", "tv", "web"];
const KIND_BG: Partial<Record<SourceKind, string>> = {
  telegram: "bg-[#2aabee] text-white", instagram: "bg-gradient-to-br from-[#f58529] via-[#dd2a7b] to-[#8134af] text-white",
  olx: "bg-[#002f34] text-[#23e5db]", tv: "bg-violet text-white", youtube: "bg-[#ff0033] text-white", rss: "bg-[#f26522] text-white",
};
const PER = 25;

function StatusPill({ src }: { src: Source }) {
  const s = useStrings();
  if (!src.active) return <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-ink-2">{s.sources.paused}</span>;
  if (!src.last_status) return <span className="text-xs text-ink-2">{s.sources.never}</span>;
  const err = src.last_status.startsWith("error");
  return (
    <span title={src.last_status}
      className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${err ? "bg-crit-bg text-[#b42324]" : "bg-good-bg text-good-text"}`}>
      {err ? s.sources.error : src.last_status.replace(/^ok: /, "ok · ")}
    </span>
  );
}

export function SourcesPage() {
  const s = useStrings();
  const chief = useIsChief();
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["sources"], queryFn: api.sources, refetchInterval: 20_000 });
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, staleTime: 60_000 });
  // демо: Instagram без токена Meta, OLX и ТВ без подключённого доступа
  const isDemo = (k: SourceKind) => (k === "instagram" ? !health.data?.instagram_api : k === "olx" || k === "tv") && !!health.data?.demo_sources;
  const [importMsg, setImportMsg] = useState<string | null>(null);
  const importFile = useMutation({
    mutationFn: async (v: { id: number; file: File }) => {
      const items = JSON.parse(await v.file.text());
      return api.importSource(v.id, Array.isArray(items) ? items : [items]);
    },
    onSuccess: (r) => { setImportMsg(s.sources.imported(r.added)); refresh(); },
    onError: (e) => setImportMsg(e instanceof Error ? e.message : String(e)),
  });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["sources"] });
    void qc.invalidateQueries({ queryKey: ["feed"] });
  };
  const [formOpen, setFormOpen] = useState(false);
  const [kind, setKind] = useState<Source["kind"]>("telegram");
  const [target, setTarget] = useState("");
  const [title, setTitle] = useState("");
  const [interval, setInterval] = useState(30);
  const add = useMutation({
    mutationFn: () => api.addSource({ kind, target: target.trim(), title: title.trim() || undefined, interval_min: interval }),
    onSuccess: () => {
      setTarget("");
      setTitle("");
      setFormOpen(false);
      refresh();
    },
  });
  const update = useMutation({ mutationFn: (v: { id: number; active: boolean }) => api.updateSource(v.id, { active: v.active }), onSuccess: refresh });
  const remove = useMutation({ mutationFn: (id: number) => api.deleteSource(id), onSuccess: refresh });
  const [running, setRunning] = useState<number | null>(null);
  const run = useMutation({
    mutationFn: (id: number) => {
      setRunning(id);
      return api.runSource(id);
    },
    onSettled: () => {
      setRunning(null);
      refresh();
    },
  });

  const [search, setSearch] = useState("");
  const [kindFilter, setKindFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const needle = search.trim().toLowerCase().replace(/^@/, "");
  const rows = (list.data ?? []).filter((src) => {
    if (needle && !`${src.title ?? ""} ${src.target}`.toLowerCase().includes(needle)) return false;
    if (kindFilter && src.kind !== kindFilter) return false;
    const st = !src.active ? "paused" : src.last_status?.startsWith("error") ? "error" : "ok";
    return !statusFilter || st === statusFilter;
  });
  const pageRows = rows.slice((page - 1) * PER, page * PER);
  const field = "rounded-lg border border-line bg-white px-3 py-2 text-sm";
  const iconBtn = "rounded-lg p-1.5 hover:bg-slate-100 disabled:opacity-40";

  return (
    <div className="space-y-4">
      <PageHeader title={s.sources.title} subtitle={s.sources.hint}
        right={chief ? (
          <button type="button" onClick={() => setFormOpen(!formOpen)}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-500 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-600">
            {formOpen ? <X className="h-4 w-4" aria-hidden /> : <Plus className="h-4 w-4" aria-hidden />}
            {s.sources.addSource}
          </button>
        ) : <span className="text-sm text-ink-2">{s.sources.readOnly}</span>} />

      {chief && formOpen && (
        <Card>
          <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
            <label className="text-sm">
              <span className="mb-1 block text-ink-2">{s.sources.kind.telegram.split(" ")[0]}</span>
              <select value={kind} onChange={(e) => setKind(e.target.value as Source["kind"])} className={field}>
                {KINDS.map((k) => <option key={k} value={k}>{s.sources.kind[k]}</option>)}
              </select>
            </label>
            <label className="min-w-64 flex-1 text-sm">
              <span className="mb-1 block text-ink-2">{s.sources.target}</span>
              <input value={target} onChange={(e) => setTarget(e.target.value)} placeholder={s.sources.placeholder[kind]} className={`${field} w-full`} />
            </label>
            <label className="text-sm">
              <span className="mb-1 block text-ink-2">{s.sources.name}</span>
              <input value={title} onChange={(e) => setTitle(e.target.value)} className={`${field} w-48`} />
            </label>
            <label className="text-sm">
              <span className="mb-1 block text-ink-2">{s.sources.interval}</span>
              <input type="number" min={5} max={1440} value={interval} onChange={(e) => setInterval(Number(e.target.value))} className={`${field} w-24`} />
            </label>
            <button type="submit" disabled={!target.trim() || add.isPending}
              className="rounded-lg bg-brand-500 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-600 disabled:opacity-50">
              {s.sources.add}
            </button>
          </form>
          {add.error && <div className="mt-3"><ErrorBox error={add.error} /></div>}
        </Card>
      )}

      {list.isPending && <Loading />}
      {list.error && <ErrorBox error={list.error} />}
      {list.data && (
        <section className="overflow-hidden rounded-2xl border border-line bg-white shadow-[0_1px_2px_rgba(16,24,40,0.04)]">
          <div className="flex flex-wrap items-center gap-2 px-4 py-3">
            <label className="relative min-w-64 flex-1">
              <span className="sr-only">{s.sources.search}</span>
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-2" aria-hidden />
              <input value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} placeholder={s.sources.search}
                className={`${field} w-full pl-9`} />
            </label>
            <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }} className={field} aria-label={s.sources.status}>
              <option value="">{s.sources.allStatuses}</option>
              <option value="ok">{s.sources.ok}</option>
              <option value="error">{s.sources.error}</option>
              <option value="paused">{s.sources.paused}</option>
            </select>
            <select value={kindFilter} onChange={(e) => { setKindFilter(e.target.value); setPage(1); }} className={field} aria-label={s.sources.allKinds}>
              <option value="">{s.sources.allKinds}</option>
              {KINDS.map((k) => <option key={k} value={k}>{s.sources.kind[k]}</option>)}
            </select>
          </div>
          {importMsg && <p className="mx-4 mb-3 rounded-lg bg-brand-50 px-3 py-2 text-sm">{importMsg}</p>}
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-ink-2">
                <tr>
                  <th className="py-2.5 pl-4 pr-3 font-medium">{s.sources.name}</th>
                  <th className="px-3 py-2.5 font-medium">{s.sources.lastRun}</th>
                  <th className="px-3 py-2.5 font-medium">{s.sources.status}</th>
                  <th className="px-3 py-2.5 text-right font-medium">{s.sources.posts}</th>
                  <th className="px-3 py-2.5 text-right font-medium">{s.sources.adLike}</th>
                  {chief && <th className="py-2.5 pl-3 pr-4"><span className="sr-only">…</span></th>}
                </tr>
              </thead>
              <tbody>
                {pageRows.map((src) => {
                  const Icon = KIND_ICON[src.kind] ?? Globe;
                  return (
                    <tr key={src.id} className={`border-t border-line hover:bg-brand-50/40 ${src.active ? "" : "opacity-60"}`}>
                      <td className="py-3 pl-4 pr-3">
                        <span className="flex items-center gap-2.5">
                          <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-full ${KIND_BG[src.kind] ?? "bg-slate-100 text-ink-2"}`}>
                            <Icon className="h-3.5 w-3.5" aria-hidden />
                          </span>
                          <span className="min-w-0">
                            <span className="flex items-center gap-2">
                              <Link to={src.kind === "tv" ? `/tv?source=${src.id}` : `/?tab=all&source=${src.id}&all=1`}
                                className="truncate font-semibold hover:underline">{src.title || src.target}</Link>
                              {isDemo(src.kind) && (
                                <span title={s.sources.demoHint} className="shrink-0 rounded-full bg-violet-bg px-2 py-0.5 text-[11px] font-semibold uppercase text-violet">
                                  {s.sources.demo}
                                </span>
                              )}
                            </span>
                            <span className="block truncate text-xs text-ink-2">
                              {s.sources.kind[src.kind]} · {src.kind === "telegram" || src.kind === "instagram" ? `@${src.target}` : src.target} · {src.interval_min} мин
                            </span>
                          </span>
                        </span>
                      </td>
                      <td className="tabular whitespace-nowrap px-3 py-3 text-ink-2">{src.last_run_at ? fmtDateTime(src.last_run_at) : s.sources.never}</td>
                      <td className="px-3 py-3"><StatusPill src={src} /></td>
                      <td className="tabular px-3 py-3 text-right">{src.posts}</td>
                      <td className="tabular px-3 py-3 text-right font-semibold">{src.ad_like}</td>
                      {chief && (
                        <td className="whitespace-nowrap py-3 pl-3 pr-4 text-right">
                          {src.kind === "olx" && (
                            <label title={s.sources.importJson} className={`${iconBtn} inline-block cursor-pointer text-brand-700`}>
                              <Upload className="h-4 w-4" aria-hidden />
                              <span className="sr-only">{s.sources.importJson}</span>
                              <input type="file" accept="application/json,.json" className="hidden"
                                onChange={(e) => { const f = e.target.files?.[0]; if (f) importFile.mutate({ id: src.id, file: f }); e.target.value = ""; }} />
                            </label>
                          )}
                          <button type="button" disabled={running === src.id} onClick={() => run.mutate(src.id)} title={s.sources.run}
                            aria-label={s.sources.run} className={`${iconBtn} text-brand-700`}>
                            <RefreshCw className={`h-4 w-4 ${running === src.id ? "animate-spin" : ""}`} aria-hidden />
                          </button>
                          <button type="button" onClick={() => update.mutate({ id: src.id, active: !src.active })}
                            title={src.active ? s.sources.pause : s.sources.resume} aria-label={src.active ? s.sources.pause : s.sources.resume}
                            className={`${iconBtn} text-ink-2`}>
                            {src.active ? <Pause className="h-4 w-4" aria-hidden /> : <Play className="h-4 w-4" aria-hidden />}
                          </button>
                          <button type="button" onClick={() => window.confirm(s.sources.confirmDelete) && remove.mutate(src.id)}
                            title={s.sources.remove} aria-label={s.sources.remove} className={`${iconBtn} text-crit hover:bg-crit-bg`}>
                            <Trash2 className="h-4 w-4" aria-hidden />
                          </button>
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <TableFooter page={page} per={PER} total={rows.length} onPage={setPage} />
        </section>
      )}
    </div>
  );
}
