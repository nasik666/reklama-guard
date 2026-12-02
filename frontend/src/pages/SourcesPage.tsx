import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { api, type Source } from "../api";
import { Card, ErrorBox, Loading } from "../components/ui";
import { fmtDateTime, useIsChief, useStrings } from "../session";

export function SourcesPage() {
  const s = useStrings();
  const chief = useIsChief();
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["sources"], queryFn: api.sources, refetchInterval: 20_000 });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["sources"] });
    void qc.invalidateQueries({ queryKey: ["feed"] });
  };
  const [kind, setKind] = useState<Source["kind"]>("telegram");
  const [target, setTarget] = useState("");
  const [title, setTitle] = useState("");
  const [interval, setInterval] = useState(30);
  const add = useMutation({
    mutationFn: () => api.addSource({ kind, target: target.trim(), title: title.trim() || undefined, interval_min: interval }),
    onSuccess: () => {
      setTarget("");
      setTitle("");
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

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">{s.sources.title}</h1>
        <p className="mt-1 text-ink-2">{s.sources.hint}</p>
      </div>
      {chief ? (
        <Card>
          <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
            <label className="text-sm">
              <span className="mb-1 block text-ink-2">{s.sources.kind.telegram.split(" ")[0]}</span>
              <select value={kind} onChange={(e) => setKind(e.target.value as Source["kind"])} className="rounded-lg border border-line bg-white px-2 py-1.5">
                {(["telegram", "web", "rss"] as const).map((k) => <option key={k} value={k}>{s.sources.kind[k]}</option>)}
              </select>
            </label>
            <label className="min-w-64 flex-1 text-sm">
              <span className="mb-1 block text-ink-2">{s.sources.target}</span>
              <input value={target} onChange={(e) => setTarget(e.target.value)} placeholder={s.sources.targetPh} className="w-full rounded-lg border border-line px-3 py-1.5" />
            </label>
            <label className="text-sm">
              <span className="mb-1 block text-ink-2">{s.sources.name}</span>
              <input value={title} onChange={(e) => setTitle(e.target.value)} className="w-48 rounded-lg border border-line px-3 py-1.5" />
            </label>
            <label className="text-sm">
              <span className="mb-1 block text-ink-2">{s.sources.interval}</span>
              <input type="number" min={5} max={1440} value={interval} onChange={(e) => setInterval(Number(e.target.value))} className="w-24 rounded-lg border border-line px-3 py-1.5" />
            </label>
            <button type="submit" disabled={!target.trim() || add.isPending} className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-800 disabled:opacity-50">
              {s.sources.add}
            </button>
          </form>
          {add.error && <div className="mt-3"><ErrorBox error={add.error} /></div>}
        </Card>
      ) : (
        <p className="text-sm text-ink-2">{s.sources.readOnly}</p>
      )}

      {list.isPending && <Loading />}
      {list.error && <ErrorBox error={list.error} />}
      {list.data && (
        <Card>
          <table className="w-full text-left text-sm">
            <thead className="text-ink-2">
              <tr>
                <th className="py-1.5 font-normal">{s.sources.name}</th>
                <th className="py-1.5 font-normal">{s.sources.lastRun}</th>
                <th className="py-1.5 font-normal">{s.sources.status}</th>
                <th className="py-1.5 text-right font-normal">{s.sources.posts}</th>
                <th className="py-1.5 text-right font-normal">{s.sources.adLike}</th>
                {chief && <th />}
              </tr>
            </thead>
            <tbody>
              {list.data.map((src) => (
                <tr key={src.id} className={`border-t border-line ${src.active ? "" : "opacity-60"}`}>
                  <td className="py-2">
                    <Link to={`/?tab=all&source=${src.id}&all=1`} className="font-medium hover:underline">{src.title || src.target}</Link>
                    <div className="text-xs text-ink-2">
                      {s.sources.kind[src.kind]} · {src.kind === "telegram" ? `@${src.target}` : src.target} · {src.interval_min} мин
                      {!src.active && ` · ${s.sources.paused}`}
                    </div>
                  </td>
                  <td className="py-2 text-ink-2">{src.last_run_at ? fmtDateTime(src.last_run_at) : s.sources.never}</td>
                  <td className={`py-2 ${src.last_status?.startsWith("error") ? "text-crit" : "text-ink-2"}`}>{src.last_status ?? "—"}</td>
                  <td className="tabular py-2 text-right">{src.posts}</td>
                  <td className="tabular py-2 text-right">{src.ad_like}</td>
                  {chief && (
                    <td className="py-2 text-right whitespace-nowrap">
                      <button type="button" disabled={running === src.id} onClick={() => run.mutate(src.id)} className="rounded-md px-2 py-1 text-brand-800 hover:bg-brand-50 disabled:opacity-50">
                        {running === src.id ? "…" : s.sources.run}
                      </button>
                      <button type="button" onClick={() => update.mutate({ id: src.id, active: !src.active })} className="rounded-md px-2 py-1 text-ink-2 hover:bg-slate-100">
                        {src.active ? s.sources.pause : s.sources.resume}
                      </button>
                      <button type="button" onClick={() => window.confirm(s.sources.confirmDelete) && remove.mutate(src.id)} className="rounded-md px-2 py-1 text-crit hover:bg-crit-bg">
                        {s.sources.remove}
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
