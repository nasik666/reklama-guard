import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { api, type ChannelStat, type Funnel, type Stats } from "../api";
import { Card, ErrorBox, Loading } from "../components/ui";
import { fmtDate, useCategoryName, useStrings } from "../session";

// dataviz: одна серия -> один цвет (#257de0, прошёл валидатор), без легенды; текст — нейтральными чернилами;
// столбцы <= 24px, скругление 4px только у конца данных; подсказка при наведении и фокусе; рядом — таблица.
const SERIES = "#257de0";
// этапы работы (порядковая шкала, один оттенок от светлого к тёмному; validate_palette.js --ordinal: PASS)
const STAGE = { untouched: "#84b9f3", waiting: "#2370cd", decided: "#0e3d7e" } as const;
const num = (n: number) => n.toLocaleString("ru-RU");

function TableToggle({ children }: { children: ReactNode }) {
  const s = useStrings();
  return (
    <details className="mt-3 text-sm">
      <summary className="cursor-pointer text-brand-800">{s.common.showTable}</summary>
      <div className="mt-2">{children}</div>
    </details>
  );
}

/** Шаг воронки: крупное число + пояснение, весь блок — ссылка в нужную вкладку ленты. */
function Step({ to, label, value, hint, extra, last }: {
  to: string; label: string; value: number; hint: string; extra?: string; last?: boolean;
}) {
  return (
    <li className="relative flex">
      <Link
        to={to}
        className="flex w-full flex-col rounded-xl border border-line bg-white px-4 py-3 outline-none hover:border-brand-500 focus-visible:ring-2 focus-visible:ring-brand-500"
      >
        <span className="text-sm text-ink-2">{label}</span>
        <span className="tabular mt-1 text-3xl font-semibold">{num(value)}</span>
        <span className="mt-1 text-xs text-ink-2">{hint}</span>
        {extra && <span className="mt-0.5 text-xs text-ink-2">{extra}</span>}
      </Link>
      {!last && (
        <span aria-hidden className="absolute -right-3 top-1/2 z-10 hidden -translate-y-1/2 text-lg text-ink-2 lg:block">
          →
        </span>
      )}
    </li>
  );
}

function FunnelRow({ st }: { st: Stats }) {
  const s = useStrings();
  const f = st.funnel;
  const cost = st.ai_cost.avg_usd !== null ? s.dash.costHint(st.ai_cost.avg_usd.toFixed(2), st.ai_cost.measured) : undefined;
  const precision = st.inspector_precision !== null ? s.dash.precisionHint(Math.round(st.inspector_precision * 100)) : undefined;
  return (
    <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <Step to="/?tab=all&all=1" label={s.dash.collected} value={f.collected} hint={s.dash.collectedHint(st.sources)} />
      <Step to="/?tab=all" label={s.dash.adLike} value={f.ad_like} hint={s.dash.adLikeHint} />
      <Step to="/?tab=checked" label={s.dash.reviewed} value={f.reviewed} hint={s.dash.reviewedHint} extra={cost} />
      <Step to="/?tab=confirmed" label={s.dash.decided} value={f.decided} hint={s.dash.decidedHint(f.confirmed, f.rejected, f.expert)}
        extra={precision} last />
    </ol>
  );
}

/** Полоса «где что сейчас»: все похожие на рекламу посты по этапам работы. */
function StatusStrip({ f }: { f: Funnel }) {
  const s = useStrings();
  const [tip, setTip] = useState<string | null>(null);
  const parts = [
    { key: "untouched", label: s.dash.untouched, hint: s.dash.untouchedHint, value: f.untouched, color: STAGE.untouched, to: "/" },
    { key: "waiting", label: s.dash.waiting, hint: s.dash.waitingHint, value: f.waiting, color: STAGE.waiting, to: "/?tab=checked" },
    { key: "decided", label: s.dash.decidedState, hint: s.dash.decidedStateHint, value: f.decided, color: STAGE.decided, to: "/?tab=confirmed" },
  ];
  const total = Math.max(1, f.ad_like);
  const pct = (v: number) => Math.round((v / total) * 100);
  return (
    <Card title={s.dash.statusTitle} right={<span className="text-sm text-ink-2">{s.dash.statusSubtitle(f.ad_like)}</span>}>
      <div className="relative flex h-6 w-full gap-[2px] overflow-visible">
        {parts.filter((p) => p.value > 0).map((p, i, arr) => (
          <div
            key={p.key}
            tabIndex={0}
            role="img"
            aria-label={`${p.label}: ${p.value} (${pct(p.value)}%)`}
            onPointerEnter={() => setTip(p.key)}
            onPointerLeave={() => setTip(null)}
            onFocus={() => setTip(p.key)}
            onBlur={() => setTip(null)}
            className={`relative h-full outline-none focus-visible:ring-2 focus-visible:ring-brand-500 ${i === 0 ? "rounded-l" : ""} ${
              i === arr.length - 1 ? "rounded-r" : ""} ${tip === p.key ? "brightness-110" : ""}`}
            style={{ flexGrow: p.value, flexBasis: 0, minWidth: 6, background: p.color }}
          >
            {tip === p.key && (
              <div className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-1 -translate-x-1/2 whitespace-nowrap rounded-md border border-line bg-white px-2 py-1 text-xs shadow-sm">
                <div className="tabular font-semibold">
                  {num(p.value)} <span className="font-normal text-ink-2">· {pct(p.value)}%</span>
                </div>
                <div className="text-ink-2">{p.label}</div>
              </div>
            )}
          </div>
        ))}
      </div>
      <ul className="mt-4 grid gap-3 sm:grid-cols-3">
        {parts.map((p) => (
          <li key={p.key}>
            <Link to={p.to} className="group flex items-start gap-2 rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-brand-500">
              <span aria-hidden className="mt-1.5 h-3 w-3 shrink-0 rounded-sm" style={{ background: p.color }} />
              <span>
                <span className="block text-sm font-medium group-hover:underline">
                  {p.label} — <span className="tabular">{num(p.value)}</span>
                  <span className="tabular font-normal text-ink-2"> ({pct(p.value)}%)</span>
                </span>
                <span className="block text-xs text-ink-2">{p.hint}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function CategoryBars({ data }: { data: [string, number][] }) {
  const name = useCategoryName();
  const s = useStrings();
  const max = Math.max(1, ...data.map(([, v]) => v));
  return (
    <>
      <ul className="space-y-2">
        {data.map(([id, v]) => (
          <li
            key={id}
            tabIndex={0}
            aria-label={`${name(id)}: ${v}`}
            title={`${name(id)}: ${v}`}
            className="group grid grid-cols-[minmax(0,14rem)_1fr] items-center gap-3 rounded outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
          >
            <span className="truncate text-sm">{name(id)}</span>
            <div className="flex items-center gap-2">
              <div
                className="h-4 rounded-r group-hover:brightness-110"
                style={{ width: `${(v / max) * 100}%`, minWidth: 2, background: SERIES }}
              />
              <span className="tabular text-sm">{v}</span>
            </div>
          </li>
        ))}
      </ul>
      <TableToggle>
        <table className="w-full text-left">
          <thead className="text-ink-2">
            <tr>
              <th className="py-1 font-normal">{s.dash.categoryCol}</th>
              <th className="py-1 text-right font-normal">{s.dash.casesCol}</th>
            </tr>
          </thead>
          <tbody className="tabular">
            {data.map(([id, v]) => (
              <tr key={id} className="border-t border-line">
                <td className="py-1">{name(id)}</td>
                <td className="py-1 text-right">{v}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableToggle>
    </>
  );
}

function DayColumns({ data }: { data: { day: string; posts: number; ads: number; cases: number }[] }) {
  const s = useStrings();
  const [tip, setTip] = useState<number | null>(null);
  const max = Math.max(1, ...data.map((d) => d.ads));
  const maxIdx = data.findIndex((d) => d.ads === max);
  const H = 140;
  return (
    <>
      <div className="relative">
        <div className="flex items-end gap-[2px] border-b border-axis" style={{ height: H + 22 }}>
          {data.map((d, i) => {
            const h = (d.ads / max) * H;
            return (
              <div
                key={d.day}
                tabIndex={0}
                aria-label={`${fmtDate(d.day)}: ${s.dash.adsCol} ${d.ads}, ${s.dash.postsCol} ${d.posts}`}
                onPointerEnter={() => setTip(i)}
                onPointerLeave={() => setTip(null)}
                onFocus={() => setTip(i)}
                onBlur={() => setTip(null)}
                className="relative flex h-full min-w-[10px] max-w-[24px] flex-1 flex-col items-center justify-end outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
              >
                {i === maxIdx && d.ads > 0 && <span className="tabular mb-1 text-xs">{d.ads}</span>}
                <div
                  className={`w-full rounded-t ${tip === i ? "brightness-110" : ""}`}
                  style={{ height: Math.max(d.ads ? 2 : 0, h), background: SERIES }}
                />
                {tip === i && (
                  <div className="pointer-events-none absolute bottom-full z-10 mb-1 whitespace-nowrap rounded-md border border-line bg-white px-2 py-1 text-xs shadow-sm">
                    <div className="tabular font-semibold">
                      {d.ads} <span className="font-normal text-ink-2">{s.dash.adsCol.toLowerCase()}</span>
                    </div>
                    <div className="text-ink-2">
                      {fmtDate(d.day)} · {s.dash.postsCol.toLowerCase()} {d.posts} · {s.dash.casesCol.toLowerCase()} {d.cases}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
        {data.length > 0 && (
          <div className="tabular mt-1 flex justify-between text-xs text-ink-2">
            <span>{fmtDate(data[0].day)}</span>
            <span>{fmtDate(data[data.length - 1].day)}</span>
          </div>
        )}
      </div>
      <TableToggle>
        <table className="w-full text-left">
          <thead className="text-ink-2">
            <tr>
              <th className="py-1 font-normal">{s.dash.dayCol}</th>
              <th className="py-1 text-right font-normal">{s.dash.postsCol}</th>
              <th className="py-1 text-right font-normal">{s.dash.adsCol}</th>
              <th className="py-1 text-right font-normal">{s.dash.casesCol}</th>
            </tr>
          </thead>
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

function ChannelTable({ rows }: { rows: ChannelStat[] }) {
  const s = useStrings();
  const cols: [keyof ChannelStat, string][] = [
    ["posts", s.dash.postsCol], ["ad_like", s.dash.adsCol], ["reviewed", s.dash.reviewedCol],
    ["waiting", s.dash.waitingCol], ["decided", s.dash.decidedCol],
  ];
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="text-ink-2">
          <tr>
            <th className="py-1.5 font-normal">{s.common.channel}</th>
            {cols.map(([k, label]) => (
              <th key={k} className="py-1.5 pl-3 text-right font-normal">{label}</th>
            ))}
          </tr>
        </thead>
        <tbody className="tabular">
          {rows.map((c) => (
            <tr key={c.channel ?? "—"} className="border-t border-line">
              <td className="py-1.5">
                {c.channel === null ? (
                  <Link to="/?tab=complaints" className="hover:underline">{s.dash.complaintsRow}</Link>
                ) : c.source_id !== null ? (
                  <Link to={`/?tab=all&source=${c.source_id}`} className="hover:underline">@{c.channel}</Link>
                ) : (
                  `@${c.channel}`
                )}
              </td>
              {cols.map(([k]) => (
                <td key={k} className={`py-1.5 pl-3 text-right ${c[k] ? "" : "text-ink-2"}`}>{c[k] ?? 0}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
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
      <FunnelRow st={st} />
      <StatusStrip f={st.funnel} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title={s.dash.byDay}>
          <DayColumns data={st.by_day.slice(-30)} />
        </Card>
        <Card title={s.dash.byCategory}>
          <CategoryBars data={cats} />
        </Card>
      </div>
      <Card title={s.dash.byChannel}>
        <ChannelTable rows={st.by_channel} />
      </Card>
    </div>
  );
}
