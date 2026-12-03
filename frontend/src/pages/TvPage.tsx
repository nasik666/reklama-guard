import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ChevronRight, Clock, Info, RefreshCw, ShieldCheck, Tv, Volume2 } from "lucide-react";
import { Fragment, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api, type TvReport, type TvViolation } from "../api";
import { Card, ErrorBox, KpiTile, Loading, PageHeader } from "../components/ui";
import { useIsChief, useStrings } from "../session";

// одна серия — один цвет; превышение лимита — статусный красный, всегда с подписью в легенде и подсказке
const SERIES = "#257de0";
const OVER = "#dc3c3d";
const timeFmt = new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Tashkent" });
const hhmm = (iso: string) => timeFmt.format(new Date(iso));
const pct = (x: number) => Math.round(x * 1000) / 10;
const dur = (sec: number) => (sec >= 60 ? `${Math.floor(sec / 60)} мин ${sec % 60 ? `${sec % 60} с` : ""}`.trim() : `${sec} с`);

function HourChart({ rep }: { rep: TvReport }) {
  const s = useStrings();
  const [tip, setTip] = useState<number | null>(null);
  const H = 180;
  const max = Math.max(0.3, ...rep.hours.map((h) => h.share));
  const limitY = H - (rep.limits.hour / max) * H;
  return (
    <>
      <div style={{ height: H + 20 }}>
        <div className="relative flex items-end gap-[3px] border-b border-axis" style={{ height: H }}>
          {/* линия лимита 20% поверх столбцов */}
          <div className="pointer-events-none absolute z-10 flex justify-end border-t-2 border-dashed border-crit"
            style={{ left: 0, right: 0, top: limitY }}>
            <span className="-mt-5 rounded bg-white/90 px-1 text-xs font-medium text-[#b42324]">{s.tv.limitLine}</span>
          </div>
          {rep.hours.map((h, i) => {
            const over = h.air_seconds >= 1800 && h.share > rep.limits.hour;
            return (
              <div key={h.hour} tabIndex={0} aria-label={`${h.hour}:00 — ${pct(h.share)}%`}
                onPointerEnter={() => setTip(i)} onPointerLeave={() => setTip(null)} onFocus={() => setTip(i)} onBlur={() => setTip(null)}
                className="relative flex h-full flex-1 flex-col justify-end outline-none focus-visible:ring-2 focus-visible:ring-brand-500">
                <div className={`w-full rounded-t ${tip === i ? "brightness-110" : ""}`}
                  style={{ height: Math.max(h.ad_seconds ? 2 : 0, (h.share / max) * H), background: over ? OVER : SERIES }} />
                {tip === i && (
                  <div className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-1 -translate-x-1/2 whitespace-nowrap rounded-md border border-line bg-white px-2 py-1 text-xs shadow-sm">
                    <div className="tabular font-semibold">{pct(h.share)}% <span className="font-normal text-ink-2">{over ? s.tv.overLimit : s.tv.withinLimit}</span></div>
                    <div className="tabular text-ink-2">{String(h.hour).padStart(2, "0")}:00 · {dur(h.ad_seconds)}</div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
        <div className="tabular mt-1 flex gap-[3px] text-[11px] text-ink-2">
          {rep.hours.map((h) => <span key={h.hour} className="flex-1 text-center">{h.hour % 3 === 0 ? String(h.hour).padStart(2, "0") : ""}</span>)}
        </div>
      </div>
      <div className="mt-3 flex flex-wrap gap-4 text-xs text-ink-2">
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: SERIES }} />{s.tv.withinLimit}</span>
        <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: OVER }} />{s.tv.overLimit}</span>
      </div>
    </>
  );
}

function ViolationRow({ v }: { v: TvViolation }) {
  const s = useStrings();
  const text = v.kind === "hour_share" ? s.tv.vHour(v.hour ?? 0, pct(v.value))
    : v.kind === "day_share" ? s.tv.vDay(pct(v.value))
    : v.kind === "loudness" ? s.tv.vLoud(hhmm(v.start!), v.value)
    : s.tv.vShort(hhmm(v.start!), v.value);
  const Icon = v.kind === "loudness" ? Volume2 : v.kind === "short_program" ? Clock : AlertTriangle;
  return (
    <li className="flex items-start gap-2.5 py-2">
      <span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-crit-bg text-crit"><Icon className="h-3.5 w-3.5" aria-hidden /></span>
      <span className="text-sm">{text} <span className="text-ink-2">· ст. {v.article}</span></span>
    </li>
  );
}

function Breaks({ rep }: { rep: TvReport }) {
  const s = useStrings();
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[760px] text-left text-sm">
        <thead className="bg-slate-50 text-xs uppercase tracking-wide text-ink-2"><tr>
          <th className="py-2.5 pl-4 pr-3 font-medium">{s.tv.colTime}</th>
          <th className="px-3 py-2.5 font-medium">{s.tv.colDuration}</th>
          <th className="px-3 py-2.5 font-medium">{s.tv.colProgram}</th>
          <th className="px-3 py-2.5 text-right font-medium">{s.tv.colLoudness}</th>
          <th className="px-3 py-2.5 text-right font-medium">{s.tv.colDelta}</th>
          <th className="py-2.5 pl-3 pr-4 font-medium">{s.feed.colStatus}</th>
        </tr></thead>
        <tbody>
          {rep.breaks.map((b) => {
            const isOpen = open === b.start;
            return (
              <Fragment key={b.start}>
                <tr className="cursor-pointer border-t border-line hover:bg-brand-50/50" onClick={() => setOpen(isOpen ? null : b.start)}>
                  <td className="tabular py-2.5 pl-4 pr-3">
                    <span className="flex items-center gap-1.5">
                      <ChevronRight className={`h-4 w-4 text-ink-2 transition-transform ${isOpen ? "rotate-90" : ""}`} aria-hidden />
                      {hhmm(b.start)}–{hhmm(b.end)}
                    </span>
                  </td>
                  <td className="tabular px-3 py-2.5">{dur(b.seconds)} <span className="text-ink-2">· {s.tv.spots(b.spots.length)}</span></td>
                  <td className="px-3 py-2.5 text-ink-2">{b.program ?? "—"}</td>
                  <td className="tabular px-3 py-2.5 text-right">{b.program_lufs ?? "—"} → <b>{b.ad_lufs ?? "—"}</b></td>
                  <td className={`tabular px-3 py-2.5 text-right font-semibold ${b.too_loud ? "text-crit" : ""}`}>
                    {b.delta_lu === null ? "—" : `${b.delta_lu > 0 ? "+" : ""}${b.delta_lu} LU`}
                  </td>
                  <td className="py-2.5 pl-3 pr-4">
                    {b.too_loud || b.short_program ? (
                      <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-crit-bg px-2.5 py-0.5 text-xs font-medium text-[#b42324]">
                        ● {b.too_loud ? s.tv.loud : "< 10 мин"}
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-good-bg px-2.5 py-0.5 text-xs font-medium text-good-text">✓ {s.tv.ok}</span>
                    )}
                  </td>
                </tr>
                {isOpen && (
                  <tr className="bg-slate-50">
                    <td colSpan={6} className="px-4 py-3">
                      <p className="mb-2 text-xs font-medium text-ink-2">{s.tv.spotsTitle}</p>
                      <ul className="space-y-1.5">
                        {b.spots.map((sp) => (
                          <li key={sp.start} className="flex items-center gap-3 rounded-lg border border-line bg-white px-3 py-2">
                            <span className="tabular w-12 shrink-0 text-xs text-ink-2">{hhmm(sp.start)}</span>
                            <span className="tabular w-14 shrink-0 text-xs text-ink-2">{dur(sp.seconds)}</span>
                            <span className="tabular w-16 shrink-0 text-xs">{sp.lufs} LUFS</span>
                            <span className="line-clamp-1 flex-1">{sp.title}</span>
                            {sp.post_id && (
                              <Link to={`/posts/${encodeURIComponent(sp.post_id)}`} className="shrink-0 text-sm font-medium text-brand-700 hover:underline">
                                {s.tv.openPost} →
                              </Link>
                            )}
                          </li>
                        ))}
                      </ul>
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function TvPage() {
  const s = useStrings();
  const chief = useIsChief();
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const sources = useQuery({ queryKey: ["sources"], queryFn: api.sources });
  const channels = (sources.data ?? []).filter((x) => x.kind === "tv");
  const sourceId = Number(params.get("source")) || channels[0]?.id;
  const day = params.get("day") || undefined;
  const rep = useQuery({
    queryKey: ["tv", sourceId, day],
    queryFn: () => api.tvReport(sourceId!, day),
    enabled: !!sourceId,
    refetchInterval: 60_000,
  });
  const refresh = useMutation({
    mutationFn: () => api.runSource(sourceId!),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["tv"] });
      void qc.invalidateQueries({ queryKey: ["sources"] });
    },
  });
  const set = (k: string, v: string) => {
    const p = new URLSearchParams(params);
    if (v) p.set(k, v);
    else p.delete(k);
    if (k === "source") p.delete("day");
    setParams(p, { replace: true });
  };
  const field = "rounded-lg border border-line bg-white px-3 py-2 text-sm";
  const r = rep.data;
  const maxHour = r ? r.hours.filter((h) => h.air_seconds >= 1800).reduce((a, h) => (h.share > a.share ? h : a), r.hours[0]) : null;
  const ads = r ? r.breaks.reduce((n, b) => n + b.spots.length, 0) : 0;

  return (
    <div className="space-y-4">
      <PageHeader title={s.tv.title} subtitle={s.tv.subtitle}
        right={channels.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <select value={sourceId ?? ""} onChange={(e) => set("source", e.target.value)} aria-label={s.tv.channel} className={field}>
              {channels.map((c) => <option key={c.id} value={c.id}>{c.title || c.target}</option>)}
            </select>
            {r && r.days.length > 0 && (
              <select value={r.day} onChange={(e) => set("day", e.target.value)} aria-label={s.tv.day} className={field}>
                {r.days.map((d) => <option key={d} value={d}>{d.split("-").reverse().join(".")}</option>)}
              </select>
            )}
            {chief && (
              <button type="button" onClick={() => refresh.mutate()} disabled={refresh.isPending} title={s.sources.run}
                className="inline-flex items-center gap-2 rounded-lg border border-line bg-white px-3 py-2 text-sm hover:bg-slate-50 disabled:opacity-50">
                <RefreshCw className={`h-4 w-4 ${refresh.isPending ? "animate-spin" : ""}`} aria-hidden />{s.sources.run}
              </button>
            )}
          </div>
        )} />

      {(r?.demo ?? true) && (
        <div className="flex items-start gap-3 rounded-2xl border border-violet/30 bg-violet-bg/60 px-4 py-3 text-sm">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-violet" aria-hidden />
          <span>{s.tv.demoBanner}</span>
        </div>
      )}

      {sources.isPending && <Loading />}
      {sources.data && channels.length === 0 && (
        <Card><p className="py-6 text-center text-ink-2">{s.tv.noChannels} {chief && <Link to="/sources" className="text-brand-700 hover:underline">{s.nav.sources} →</Link>}</p></Card>
      )}
      {rep.isPending && sourceId && <Loading />}
      {rep.error && <ErrorBox error={rep.error} />}

      {r && (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <KpiTile icon={Tv} tone={r.day_share > r.limits.day ? "crit" : "good"} value={`${pct(r.day_share)}%`} label={s.tv.dayShare}
              hint={s.tv.limit(r.limits.day * 100)} />
            <KpiTile icon={Clock} tone={maxHour && maxHour.share > r.limits.hour ? "crit" : "good"}
              value={maxHour ? `${pct(maxHour.share)}%` : "—"} label={s.tv.maxHour}
              hint={maxHour ? `${s.tv.atHour(maxHour.hour)} · ${s.tv.limit(r.limits.hour * 100)}` : undefined} />
            <KpiTile icon={Volume2} tone="blue" value={r.breaks.length} label={s.tv.breaks} hint={s.tv.spots(ads)} />
            <KpiTile icon={r.violations.length ? AlertTriangle : ShieldCheck} tone={r.violations.length ? "warn" : "good"}
              value={r.violations.length} label={s.tv.violations} />
          </div>

          <div className="grid gap-4 xl:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
            <Card title={s.tv.byHour}><HourChart rep={r} /></Card>
            <Card title={s.tv.violationsTitle}>
              {r.violations.length === 0 ? <p className="text-sm text-good-text">✓ {s.tv.noViolations}</p> : (
                <ul className="max-h-72 divide-y divide-line overflow-y-auto">{r.violations.map((v, i) => <ViolationRow key={i} v={v} />)}</ul>
              )}
            </Card>
          </div>

          <section className="overflow-hidden rounded-2xl border border-line bg-white shadow-[0_1px_2px_rgba(16,24,40,0.04)]">
            <h2 className="px-5 pb-3 pt-4 text-base font-semibold">{s.tv.breaksTitle}</h2>
            <Breaks rep={r} />
          </section>
        </>
      )}

      <Card title={s.tv.howTitle}>
        <ol className="list-decimal space-y-1.5 pl-5 text-sm text-ink-2">
          <li>{s.tv.how1}</li>
          <li>{s.tv.how2}</li>
          <li>{s.tv.how3}</li>
        </ol>
      </Card>
    </div>
  );
}
