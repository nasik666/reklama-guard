import { useQuery } from "@tanstack/react-query";
import { Fragment, useState } from "react";
import { Link } from "react-router";
import { api, type LinkRow } from "../api";
import { Card, ErrorBox, Loading, StateBadge } from "../components/ui";
import { fmtDate, useCategoryName, useStrings } from "../session";

function Detail({ row }: { row: LinkRow }) {
  const name = useCategoryName();
  const s = useStrings();
  const q = useQuery({ queryKey: ["link", row.kind, row.value], queryFn: () => api.link(row.kind, row.value) });
  if (q.isPending) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <ul className="space-y-2">
      {q.data.map((p) => (
        <li key={p.post_id} className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
          <div className="flex flex-wrap items-center gap-2 text-xs text-ink-2">
            <span>{p.channel ? `@${p.channel}` : "—"}</span>
            <span>{fmtDate(p.date)}</span>
            {p.case_id && (
              <Link to={`/cases/${p.case_id}`} className="text-brand-800 hover:underline">
                {s.card.title(p.case_id)}
              </Link>
            )}
            {p.state && <StateBadge state={p.state} />}
            {p.top_category && <span>{name(p.top_category)}</span>}
          </div>
          <p className="mt-1 line-clamp-2">{p.snippet}</p>
        </li>
      ))}
    </ul>
  );
}

export function LinksPage() {
  const s = useStrings();
  const q = useQuery({ queryKey: ["links"], queryFn: api.links });
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">{s.links.title}</h1>
        <p className="mt-1 text-ink-2">{s.links.subtitle}</p>
      </div>
      {q.isPending && <Loading />}
      {q.error && <ErrorBox error={q.error} />}
      {q.data && q.data.length === 0 && <p className="py-8 text-center text-ink-2">{s.links.empty}</p>}
      {q.data && q.data.length > 0 && (
        <Card>
          <table className="w-full text-left text-sm">
            <thead className="text-ink-2">
              <tr>
                <th className="py-1.5 font-normal">{s.links.contact}</th>
                <th className="py-1.5 text-right font-normal">{s.links.channels}</th>
                <th className="py-1.5 text-right font-normal">{s.links.posts}</th>
                <th className="py-1.5 text-right font-normal">{s.links.cases}</th>
                <th className="py-1.5 pl-4 font-normal">{s.common.channel}</th>
              </tr>
            </thead>
            <tbody>
              {q.data.map((r) => {
                const key = `${r.kind}:${r.value}`;
                return (
                  <Fragment key={key}>
                    <tr
                      className="cursor-pointer border-t border-line hover:bg-slate-50"
                      onClick={() => setOpen(open === key ? null : key)}
                    >
                      <td className="py-2">
                        <span className="mr-2 rounded bg-slate-100 px-1.5 py-0.5 text-xs text-ink-2">
                          {s.links.kind[r.kind]}
                        </span>
                        <button type="button" className="font-medium hover:underline" aria-expanded={open === key}>
                          {r.kind === "phone" ? `+${r.value}` : r.kind === "telegram" ? `@${r.value}` : r.value}
                        </button>
                      </td>
                      <td className="tabular py-2 text-right font-semibold">{r.channels}</td>
                      <td className="tabular py-2 text-right">{r.posts}</td>
                      <td className="tabular py-2 text-right">{r.cases}</td>
                      <td className="py-2 pl-4 text-ink-2">{r.channel_list.map((c) => `@${c}`).join(", ")}</td>
                    </tr>
                    {open === key && (
                      <tr>
                        <td colSpan={5} className="pb-3">
                          <Detail row={r} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
