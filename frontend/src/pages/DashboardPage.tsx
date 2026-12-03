import { useQuery } from "@tanstack/react-query";
import { Ban, Bot, ChevronRight, Download, FileSearch, Layers, Send, UserCheck } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { api, type ChannelStat, type Stats } from "../api";
import { Card, ErrorBox, KpiTile, Loading, PageHeader } from "../components/ui";
import { fmtDate, useCategoryName, useStrings } from "../session";

// dataviz: одна серия -> один цвет (#257de0, прошёл валидатор); текст — нейтральными чернилами; столбцы <= 24px,
// скругление только у конца данных; подсказка при наведении и фокусе; у каждого графика — таблица.
const SERIES = "#257de0";
// этапы работы (порядковая шкала одного оттенка; validate_palette.js --ordinal: PASS)
const STAGE = { untouched: "#84b9f3", waiting: "#2370cd", decided: "#0e3d7e" } as const;
// статусы — зарезервированные цвета статусов, всегда с подписью; «не реклама» — нейтральный серый
const STATUS_COLOR = { violation: "#dc3c3d", review: "#fbb315", clean: "#0aac23", not_ad: "#cbd5e1" } as const;
const num = (n: number) => n.toLocaleString("ru-RU");
const pct = (v: number, total: number) => (total ? Math.round((v / total) * 100) : 0);

function TableToggle({ children }: { children: ReactNode }) {
  const s = useStrings();
  return (
    <details className="mt-3 text-sm">
      <summary className="cursor-pointer text-brand-700">{s.common.showTable}</summary>
      <div className="mt-2">{children}</div>
    </details>
  );
}

function KpiRow({ st }: { st: Stats }) {
  const s = useStrings();
  const navigate = useNavigate();
  const f = st.funnel;
  const cost = st.ai_cost.avg_usd !== null ? s.dash.costHint(st.ai_cost.avg_usd.toFixed(2), st.ai_cost.measured) : s.dash.reviewedHint;
  const precision = st.inspector_precision !== null ? ` · ${s.dash.precisionHint(Math.round(st.inspector_precision * 100))}` : "";
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <KpiTile icon={Layers} tone="blue" value={num(f.collected)} label={s.dash.collected} hint={s.dash.collectedHint(st.sources)}
        onClick={() => navigate("/?tab=all&all=1")} />
      <KpiTile icon={FileSearch} tone="violet" value={num(f.ad_like)} label={s.dash.adLike}
        hint={s.dash.adShare(pct(f.ad_like, f.collected))} onClick={() => navigate("/?tab=all")} />
      <KpiTile icon={Bot} tone="warn" value={num(f.reviewed)} label={s.dash.reviewed} hint={cost}
        onClick={() => navigate("/?tab=checked")} />
      <KpiTile icon={UserCheck} tone="crit" value={num(f.decided)} label={s.dash.decided}
        hint={s.dash.decidedHint(f.confirmed, f.rejected, f.expert) + precision} onClick={() => navigate("/?tab=confirmed")} />
    </div>
  );
}

/** Столбцы по дням с осью, сеткой и подсказкой. */
function DayColumns({ data }: { data: { day: string; posts: number; ads: number; cases: number }[] }) {
  const s = useStrings();
  const [tip, setTip] = useState<number | null>(null);
  const raw = Math.max(1, ...data.map((d) => d.ads));
  const step = raw <= 10 ? 2 : raw <= 50 ? 10 : raw <= 100 ? 25 : raw <= 200 ? 50 : 100;
  const max = Math.ceil(raw / step) * step;
  const ticks = Array.from({ length: max / step + 1 }, (_, i) => i * step).reverse();
  const H = 190;
  const every = Math.max(1, Math.ceil(data.length / 9)); // подписи дат — не чаще ~9 на ось
  return (
    <>
      <div className="flex gap-2">
        <div className="tabular flex flex-col justify-between pb-5 text-right text-xs text-ink-2" style={{ height: H + 20 }}>
          {ticks.map((t) => <span key={t} className="leading-none">{t}</span>)}
        </div>
        <div className="relative flex-1">
          <div className="pointer-events-none absolute inset-x-0 top-0 flex flex-col justify-between" style={{ height: H }}>
            {ticks.map((t) => <div key={t} className="border-t border-dashed border-line" />)}
          </div>
          <div className="relative flex items-end gap-[3px] border-b border-axis" style={{ height: H }}>
            {data.map((d, i) => (
              <div key={d.day} tabIndex={0}
                aria-label={`${fmtDate(d.day)}: ${s.dash.adsCol} ${d.ads}, ${s.dash.postsCol} ${d.posts}`}
                onPointerEnter={() => setTip(i)} onPointerLeave={() => setTip(null)} onFocus={() => setTip(i)} onBlur={() => setTip(null)}
                className="relative flex h-full min-w-[6px] max-w-[22px] flex-1 flex-col justify-end outline-none focus-visible:ring-2 focus-visible:ring-brand-500">
                <div className={`w-full rounded-t ${tip === i ? "brightness-110" : ""}`}
                  style={{ height: Math.max(d.ads ? 2 : 0, (d.ads / max) * H), background: SERIES }} />
                {tip === i && (
                  <div className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-1 -translate-x-1/2 whitespace-nowrap rounded-md border border-line bg-white px-2 py-1 text-xs shadow-sm">
                    <div className="tabular font-semibold">{d.ads} <span className="font-normal text-ink-2">{s.dash.adsCol.toLowerCase()}</span></div>
                    <div className="text-ink-2">{fmtDate(d.day)} · {s.dash.postsCol.toLowerCase()} {d.posts} · {s.dash.casesCol.toLowerCase()} {d.cases}</div>
                  </div>
                )}
              </div>
            ))}
          </div>
          <div className="tabular mt-1 flex gap-[3px] text-[11px] text-ink-2">
            {data.map((d, i) => (
              <span key={d.day} className="min-w-[6px] max-w-[22px] flex-1 overflow-visible whitespace-nowrap">
                {i % every === 0 ? fmtDate(d.day).slice(0, 5) : ""}
              </span>
            ))}
          </div>
        </div>
      </div>
      <TableToggle>
        <table className="w-full text-left">
          <thead className="text-ink-2"><tr>
            <th className="py-1 font-normal">{s.dash.dayCol}</th>
            <th className="py-1 text-right font-normal">{s.dash.postsCol}</th>
            <th className="py-1 text-right font-normal">{s.dash.adsCol}</th>
            <th className="py-1 text-right font-normal">{s.dash.casesCol}</th>
          </tr></thead>
          <tbody className="tabular">
            {data.map((d) => (
              <tr key={d.day} className="border-t border-line">
                <td className="py-1">{fmtDate(d.day)}</td>
                <td className="py-1 text-right">{d.posts}</td>
                <td className="py-1 text-right">{d.ads}</td>
                <td className="py-1 text-right">{d.cases}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableToggle>
    </>
  );
}

function CategoryBars({ data }: { data: [string, number][] }) {
  const name = useCategoryName();
  const s = useStrings();
  const [all, setAll] = useState(false);
  const max = Math.max(1, ...data.map(([, v]) => v));
  const shown = all ? data : data.slice(0, 7);
  return (
    <>
      <ul className="space-y-2.5">
        {shown.map(([id, v]) => (
          <li key={id} tabIndex={0} aria-label={`${name(id)}: ${v}`} title={`${name(id)}: ${v}`}
            className="group grid grid-cols-[minmax(0,15rem)_1fr] items-center gap-3 rounded outline-none focus-visible:ring-2 focus-visible:ring-brand-500">
            <span className="truncate text-sm">{name(id)}</span>
            <div className="flex items-center gap-2">
              <div className="h-3 rounded-r group-hover:brightness-110" style={{ width: `${(v / max) * 100}%`, minWidth: 3, background: SERIES }} />
              <span className="tabular text-sm font-semibold">{v}</span>
            </div>
          </li>
        ))}
      </ul>
      {data.length > 7 && (
        <button type="button" onClick={() => setAll(!all)} className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline">
          <ChevronRight className={`h-4 w-4 transition-transform ${all ? "rotate-90" : ""}`} aria-hidden />
          {all ? s.dash.showLess : s.dash.showAllCats}
        </button>
      )}
    </>
  );
}

/** Кольцо «Текущее состояние проверок» + этапы работы инспекторов. */
function ChecksDonut({ st }: { st: Stats }) {
  const s = useStrings();
  const b = st.status_breakdown;
  const parts = [
    { key: "violation", label: s.status.violation, v: b.violation, to: "/?tab=all&status=violation" },
    { key: "review", label: s.status.review, v: b.review, to: "/?tab=all&status=review" },
    { key: "clean", label: s.status.clean, v: b.clean, to: "/?tab=all&status=clean" },
    { key: "not_ad", label: s.dash.notAd, v: b.not_ad, to: "/?tab=all&all=1" },
  ] as const;
  const total = parts.reduce((n, p) => n + p.v, 0);
  const R = 52, C = 2 * Math.PI * R, GAP = total ? 3 : 0;
  let acc = 0;
  const f = st.funnel;
  const stages = [
    { label: s.dash.untouched, v: f.untouched, color: STAGE.untouched, to: "/" },
    { label: s.dash.waiting, v: f.waiting, color: STAGE.waiting, to: "/?tab=checked" },
    { label: s.dash.decidedState, v: f.decided, color: STAGE.decided, to: "/?tab=confirmed" },
  ];
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-6">
        <svg viewBox="0 0 140 140" className="h-40 w-40 shrink-0 -rotate-90" role="img" aria-label={s.dash.checksTitle}>
          <circle cx="70" cy="70" r={R} fill="none" stroke="#eef2f7" strokeWidth="18" />
          {parts.map((p) => {
            const len = total ? (p.v / total) * C : 0;
            const seg = (
              <circle key={p.key} cx="70" cy="70" r={R} fill="none" stroke={STATUS_COLOR[p.key]} strokeWidth="18"
                strokeDasharray={`${Math.max(0, len - GAP)} ${C}`} strokeDashoffset={-acc}>
                <title>{`${p.label}: ${p.v} (${pct(p.v, total)}%)`}</title>
              </circle>
            );
            acc += len;
            return seg;
          })}
          <text x="70" y="66" textAnchor="middle" className="fill-ink text-[22px] font-bold" transform="rotate(90 70 70)">{num(total)}</text>
          <text x="70" y="84" textAnchor="middle" className="fill-ink-2 text-[11px]" transform="rotate(90 70 70)">{s.dash.postsUnit}</text>
        </svg>
        <ul className="min-w-48 flex-1 space-y-2 text-sm">
          {parts.map((p) => (
            <li key={p.key}>
              <Link to={p.to} className="flex items-center gap-2 hover:underline">
                <span aria-hidden className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: STATUS_COLOR[p.key] }} />
                <span className="flex-1">{p.label}</span>
                <span className="tabular font-semibold">{num(p.v)}</span>
                <span className="tabular w-11 text-right text-ink-2">{pct(p.v, total)}%</span>
              </Link>
            </li>
          ))}
        </ul>
      </div>
      <div>
        <div className="mb-2 flex items-baseline justify-between text-sm">
          <span className="font-semibold">{s.dash.workTitle}</span>
          <span className="text-ink-2">{s.dash.statusSubtitle(f.ad_like)}</span>
        </div>
        <div className="flex h-3 w-full gap-[2px] overflow-hidden rounded-full">
          {stages.filter((x) => x.v > 0).map((x) => (
            <div key={x.label} title={`${x.label}: ${x.v}`} style={{ flexGrow: x.v, flexBasis: 0, minWidth: 6, background: x.color }} />
          ))}
        </div>
        <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm">
          {stages.map((x) => (
            <li key={x.label} className="whitespace-nowrap">
              <Link to={x.to} className="flex items-center gap-1.5 hover:underline">
                <span aria-hidden className="h-2.5 w-2.5 rounded-sm" style={{ background: x.color }} />
                {x.label} — <span className="tabular font-semibold">{num(x.v)}</span>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function SourcesTable({ rows }: { rows: ChannelStat[] }) {
  const s = useStrings();
  const [all, setAll] = useState(false);
  const totalAds = rows.reduce((n, r) => n + (r.ad_like ?? 0), 0);
  const shown = all ? rows : rows.slice(0, 5);
  const name = (c: ChannelStat) =>
    c.channel === null ? <Link to="/?tab=complaints" className="hover:underline">{s.dash.complaintsRow}</Link>
      : c.source_id !== null ? <Link to={`/?tab=all&source=${c.source_id}`} className="hover:underline">@{c.channel}</Link> : `@${c.channel}`;
  return (
    <>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-xs uppercase tracking-wide text-ink-2"><tr>
            <th className="py-2 font-medium">{s.common.channel}</th>
            <th className="py-2 pl-3 text-right font-medium">{s.dash.postsCol}</th>
            <th className="py-2 pl-3 text-right font-medium">{s.dash.adsCol}</th>
            {all && <>
              <th className="py-2 pl-3 text-right font-medium">{s.dash.reviewedCol}</th>
              <th className="py-2 pl-3 text-right font-medium">{s.dash.waitingCol}</th>
              <th className="py-2 pl-3 text-right font-medium">{s.dash.decidedCol}</th>
            </>}
            <th className="py-2 pl-3 text-right font-medium">{s.dash.share}</th>
          </tr></thead>
          <tbody className="tabular">
            {shown.map((c) => (
              <tr key={c.channel ?? "—"} className="border-t border-line">
                <td className="py-2">
                  <span className="flex items-center gap-2">
                    <span className="grid h-5 w-5 place-items-center rounded-full bg-[#2aabee] text-white"><Send className="h-3 w-3" aria-hidden /></span>
                    {name(c)}
                  </span>
                </td>
                <td className="py-2 pl-3 text-right">{c.posts}</td>
                <td className="py-2 pl-3 text-right font-semibold">{c.ad_like}</td>
                {all && <>
                  <td className="py-2 pl-3 text-right">{c.reviewed}</td>
                  <td className="py-2 pl-3 text-right">{c.waiting}</td>
                  <td className="py-2 pl-3 text-right">{c.decided}</td>
                </>}
                <td className="py-2 pl-3 text-right text-ink-2">{pct(c.ad_like ?? 0, totalAds)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > 5 && (
        <button type="button" onClick={() => setAll(!all)} className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-brand-700 hover:underline">
          <ChevronRight className={`h-4 w-4 transition-transform ${all ? "rotate-90" : ""}`} aria-hidden />
          {all ? s.dash.showLess : s.dash.showAll}
        </button>
      )}
    </>
  );
}

export function DashboardPage() {
  const s = useStrings();
  const q = useQuery({ queryKey: ["stats"], queryFn: api.stats, refetchInterval: 60_000 });
  if (q.isPending) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const st = q.data;
  if (st.posts === 0) return <p className="py-10 text-center text-ink-2">{s.dash.noData}</p>;
  const cats = Object.entries(st.by_category).filter(([id]) => id !== "language_requirement");
  return (
    <div className="space-y-4">
      <PageHeader title={s.dash.title} subtitle={s.dash.subtitle}
        right={
          <div className="flex flex-wrap items-center justify-end gap-2">
            {st.demo && st.demo.posts > 0 && (
              <span title={s.sources.demoHint} className="rounded-full bg-violet-bg px-3 py-1 text-xs font-medium text-violet">
                {s.dash.demoExcluded(st.demo.posts)}
              </span>
            )}
            <a href="/api/export/cases.csv?state=confirmed" download title={s.dash.exportHint}
              className="inline-flex items-center gap-2 rounded-lg border border-line bg-white px-3 py-2 text-sm font-medium hover:bg-slate-50">
              <Download className="h-4 w-4" aria-hidden />{s.dash.exportCases}
            </a>
            <a href="/api/export/blocking.csv" download title={s.dash.blockingHint}
              className="inline-flex items-center gap-2 rounded-lg bg-crit px-3 py-2 text-sm font-semibold text-white hover:brightness-95">
              <Ban className="h-4 w-4" aria-hidden />{s.dash.exportBlocking}
            </a>
          </div>
        } />
      <KpiRow st={st} />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
        <Card title={s.dash.byDay}><DayColumns data={st.by_day.slice(-30)} /></Card>
        <Card title={s.dash.byCategory}><CategoryBars data={cats} /></Card>
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <Card title={s.dash.checksTitle}><ChecksDonut st={st} /></Card>
        <Card title={s.dash.topSources}><SourcesTable rows={st.by_channel} /></Card>
      </div>
    </div>
  );
}
