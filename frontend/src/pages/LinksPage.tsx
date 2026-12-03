import { useQuery } from "@tanstack/react-query";
import { AtSign, Camera, ChevronRight, Globe, Phone, Search } from "lucide-react";
import { Fragment, useState } from "react";
import { Link } from "react-router";
import { api, type LinkRow } from "../api";
import { ErrorBox, Loading, PageHeader, StateBadge } from "../components/ui";
import { fmtDate, useCategoryName, useStrings } from "../session";

const KIND_ICON = { phone: Phone, telegram: AtSign, instagram: Camera, domain: Globe } as const;

function Detail({ row }: { row: LinkRow }) {
  const name = useCategoryName();
  const s = useStrings();
  const q = useQuery({ queryKey: ["link", row.kind, row.value], queryFn: () => api.link(row.kind, row.value) });
  if (q.isPending) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  return (
    <ul className="grid gap-2 md:grid-cols-2">
      {q.data.map((p) => (
        <li key={p.post_id} className="rounded-xl border border-line bg-white px-3 py-2 text-sm">
          <div className="flex flex-wrap items-center gap-2 text-xs text-ink-2">
            <span className="font-medium text-ink">{p.channel ? `@${p.channel}` : "—"}</span>
            <span>{fmtDate(p.date)}</span>
            {p.case_id ? (
              <Link to={`/cases/${p.case_id}`} className="text-brand-700 hover:underline">{s.card.title(p.case_id)}</Link>
            ) : (
              <Link to={`/posts/${encodeURIComponent(p.post_id)}`} className="text-brand-700 hover:underline">{s.post.title}</Link>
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
  const [search, setSearch] = useState("");
  const needle = search.trim().toLowerCase().replace(/^[@+]/, "");
  const rows = (q.data ?? []).filter((r) => !needle || r.value.toLowerCase().includes(needle)
    || r.channel_list.some((c) => c.toLowerCase().includes(needle)));
  const show = (r: LinkRow) => (r.kind === "phone" ? `+${r.value}` : r.kind === "telegram" ? `@${r.value}` : r.value);
  return (
    <div className="space-y-4">
      <PageHeader title={s.links.title} subtitle={s.links.subtitle} />
      {q.isPending && <Loading />}
      {q.error && <ErrorBox error={q.error} />}
      {q.data && (
        <section className="overflow-hidden rounded-2xl border border-line bg-white shadow-[0_1px_2px_rgba(16,24,40,0.04)]">
          <div className="flex flex-wrap items-center gap-3 border-b border-line px-4 pt-3">
            <span className="-mb-px border-b-2 border-brand-500 px-1 pb-2 text-sm font-semibold text-brand-700">
              {s.links.title} <span className="tabular ml-1 rounded-full bg-brand-50 px-1.5 py-0.5 text-xs">{q.data.length}</span>
            </span>
          </div>
          <div className="px-4 py-3">
            <label className="relative block max-w-md">
              <span className="sr-only">{s.links.search}</span>
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-2" aria-hidden />
              <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder={s.links.search}
                className="w-full rounded-lg border border-line bg-white py-2 pl-9 pr-3 text-sm" />
            </label>
          </div>
          {rows.length === 0 ? (
            <p className="py-10 text-center text-ink-2">{s.links.empty}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase tracking-wide text-ink-2">
                  <tr>
                    <th className="py-2.5 pl-4 pr-3 font-medium">{s.links.contact}</th>
                    <th className="px-3 py-2.5 text-right font-medium">{s.links.channels}</th>
                    <th className="px-3 py-2.5 text-right font-medium">{s.links.posts}</th>
                    <th className="px-3 py-2.5 text-right font-medium">{s.links.cases}</th>
                    <th className="py-2.5 pl-3 pr-4 font-medium">{s.common.channel}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => {
                    const key = `${r.kind}:${r.value}`;
                    const Icon = KIND_ICON[r.kind] ?? Globe;
                    const isOpen = open === key;
                    return (
                      <Fragment key={key}>
                        <tr className="cursor-pointer border-t border-line hover:bg-brand-50/50" onClick={() => setOpen(isOpen ? null : key)}>
                          <td className="py-3 pl-4 pr-3">
                            <span className="flex items-center gap-2.5">
                              <ChevronRight className={`h-4 w-4 shrink-0 text-ink-2 transition-transform ${isOpen ? "rotate-90" : ""}`} aria-hidden />
                              <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-brand-50 text-brand-700" title={s.links.kind[r.kind]}>
                                <Icon className="h-3.5 w-3.5" aria-hidden />
                              </span>
                              <button type="button" className="font-semibold hover:underline" aria-expanded={isOpen}>{show(r)}</button>
                            </span>
                          </td>
                          <td className="tabular px-3 py-3 text-right font-semibold">{r.channels}</td>
                          <td className="tabular px-3 py-3 text-right">{r.posts}</td>
                          <td className="tabular px-3 py-3 text-right">{r.cases}</td>
                          <td className="py-3 pl-3 pr-4 text-ink-2">{r.channel_list.map((c) => `@${c}`).join(", ")}</td>
                        </tr>
                        {isOpen && (
                          <tr className="bg-slate-50">
                            <td colSpan={5} className="px-4 py-3"><Detail row={r} /></td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
