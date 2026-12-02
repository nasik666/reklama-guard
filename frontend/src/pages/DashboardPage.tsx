import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { api } from "../api";
import { Card, ErrorBox, Loading } from "../components/ui";
import { fmtDate, useCategoryName, useStrings } from "../session";

// dataviz: одна серия -> один цвет (#257de0, прошёл валидатор), без легенды; текст — нейтральными чернилами;
// столбцы <= 24px, скругление 4px только у конца данных; подсказка при наведении и фокусе; рядом — таблица.
const SERIES = "#257de0";

function StatTile({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="rounded-xl border border-line bg-white px-4 py-3">
      <div className="text-sm text-ink-2">{label}</div>
      <div className="mt-1 text-2xl font-semibold">{value}</div>
      {hint && <div className="mt-0.5 text-xs text-ink-2">{hint}</div>}
    </div>
  );
}

function TableToggle({ children }: { children: ReactNode }) {
  const s = useStrings();
  return (
    <details className="mt-3 text-sm">
      <summary className="cursor-pointer text-brand-800">{s.common.showTable}</summary>
      <div className="mt-2">{children}</div>
    </details>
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
            <Link to={`/?state=all&category=${id}`} className="truncate text-sm hover:underline">
              {name(id)}
            </Link>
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

function DayColumns({ data }: { data: { day: string; posts: number; cases: number }[] }) {
  const s = useStrings();
  const [tip, setTip] = useState<number | null>(null);
  const max = Math.max(1, ...data.map((d) => d.cases));
  const maxIdx = data.findIndex((d) => d.cases === max);
  const H = 140;
  return (
    <>
      <div className="relative">
        <div className="flex items-end gap-[2px] border-b border-axis" style={{ height: H + 22 }}>
          {data.map((d, i) => {
            const h = (d.cases / max) * H;
            return (
              <div
                key={d.day}
                tabIndex={0}
                aria-label={`${fmtDate(d.day)}: ${s.dash.casesCol} ${d.cases}, ${s.dash.postsCol} ${d.posts}`}
                onPointerEnter={() => setTip(i)}
                onPointerLeave={() => setTip(null)}
                onFocus={() => setTip(i)}
                onBlur={() => setTip(null)}
                className="relative flex h-full min-w-[10px] max-w-[24px] flex-1 flex-col items-center justify-end outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
              >
                {i === maxIdx && d.cases > 0 && <span className="tabular mb-1 text-xs">{d.cases}</span>}
                <div
                  className={`w-full rounded-t ${tip === i ? "brightness-110" : ""}`}
                  style={{ height: Math.max(d.cases ? 2 : 0, h), background: SERIES }}
                />
                {tip === i && (
                  <div className="pointer-events-none absolute bottom-full z-10 mb-1 whitespace-nowrap rounded-md border border-line bg-white px-2 py-1 text-xs shadow-sm">
                    <div className="tabular font-semibold">
                      {d.cases} <span className="font-normal text-ink-2">{s.dash.casesCol.toLowerCase()}</span>
                    </div>
                    <div className="text-ink-2">
                      {fmtDate(d.day)} · {s.dash.postsCol.toLowerCase()} {d.posts}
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
              <th className="py-1 text-right font-normal">{s.dash.casesCol}</th>
            </tr>
          </thead>
          <tbody className="tabular">
            {data.map((d) => (
              <tr key={d.day} className="border-t border-line">
                <td className="py-1">{fmtDate(d.day)}</td>
                <td className="py-1 text-right">{d.posts}</td>
                <td className="py-1 text-right">{d.cases}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableToggle>
    </>
  );
}

export function DashboardPage() {
  const s = useStrings();
  const q = useQuery({ queryKey: ["stats"], queryFn: api.stats });
  if (q.isPending) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const st = q.data;
  if (st.posts === 0) return <p className="py-10 text-center text-ink-2">{s.dash.noData}</p>;
  const cats = Object.entries(st.by_category).filter(([id]) => id !== "language_requirement");
  const days = st.by_day.slice(-30);
  const active = st.cases - (st.by_state.rejected ?? 0);
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-[minmax(0,16rem)_1fr]">
        <div className="rounded-xl border border-line bg-white px-5 py-4">
          <div className="text-sm text-ink-2">{s.dash.hero}</div>
          <div className="mt-1 text-5xl font-semibold">{active.toLocaleString("ru-RU")}</div>
          <div className="mt-1 text-xs text-ink-2">{s.dash.rejectedExcluded}</div>
        </div>
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <StatTile label={s.dash.posts} value={st.posts.toLocaleString("ru-RU")} />
          <StatTile label={s.dash.channels} value={st.channels} />
          <StatTile label={s.dash.confirmed} value={st.by_state.confirmed ?? 0} />
          <StatTile
            label={s.dash.precision}
            value={st.inspector_precision === null ? "—" : `${Math.round(st.inspector_precision * 100)}%`}
            hint={s.dash.precisionHint(st.decided)}
          />
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title={s.dash.byCategory}>
          <CategoryBars data={cats} />
        </Card>
        <Card title={s.dash.byDay}>
          <DayColumns data={days} />
        </Card>
      </div>

      <Card title={s.dash.byChannel}>
        <table className="w-full text-left text-sm">
          <thead className="text-ink-2">
            <tr>
              <th className="py-1.5 font-normal">{s.common.channel}</th>
              <th className="py-1.5 text-right font-normal">{s.dash.postsCol}</th>
              <th className="py-1.5 text-right font-normal">{s.dash.casesCol}</th>
              <th className="py-1.5 text-right font-normal">{s.dash.confirmedCol}</th>
            </tr>
          </thead>
          <tbody className="tabular">
            {st.by_channel.map((c) => (
              <tr key={c.channel ?? "—"} className="border-t border-line">
                <td className="py-1.5">{c.channel ? `@${c.channel}` : "—"}</td>
                <td className="py-1.5 text-right">{c.posts}</td>
                <td className="py-1.5 text-right">{c.cases}</td>
                <td className="py-1.5 text-right">{c.confirmed ?? 0}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
