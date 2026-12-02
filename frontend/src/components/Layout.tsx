import { useMutation, useQueryClient } from "@tanstack/react-query";
import { NavLink, Outlet } from "react-router";
import { api } from "../api";
import { LANG_LABEL, type Lang } from "../i18n";
import { useMe, useSession, useStrings } from "../session";

const LANGS: Lang[] = ["ru", "uz", "uzc"];

export function Layout() {
  const s = useStrings();
  const { lang, setLang } = useSession();
  const me = useMe().data;
  const qc = useQueryClient();
  const logout = useMutation({ mutationFn: api.logout, onSuccess: () => qc.clear() });
  const chief = me?.role === "chief";
  const nav = [
    { to: "/", label: s.nav.feed, end: true },
    { to: "/dashboard", label: s.nav.dashboard },
    { to: "/links", label: s.nav.links },
    { to: "/sources", label: s.nav.sources },
    ...(chief ? [{ to: "/users", label: s.nav.users }] : []),
  ];
  return (
    <div className="min-h-screen">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-8 gap-y-3 px-6 py-3">
          <div>
            <div className="text-lg font-bold tracking-tight text-brand-800">Reklama Guard</div>
            <div className="text-xs text-ink-2">{s.brandSubtitle}</div>
          </div>
          <nav className="flex flex-wrap gap-1">
            {nav.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.end}
                className={({ isActive }) =>
                  `rounded-lg px-3 py-1.5 text-sm font-medium ${
                    isActive ? "bg-brand-50 text-brand-800" : "text-ink-2 hover:bg-slate-100 hover:text-ink"
                  }`
                }
              >
                {n.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            {me && (
              <div className="text-right text-sm leading-tight">
                <div className="font-medium">{me.full_name}</div>
                <div className="text-xs text-ink-2">
                  {s.auth.role[me.role]} · {s.feed.ai(me.ai_used_today, me.ai_daily_limit)}
                </div>
              </div>
            )}
            <button type="button" onClick={() => logout.mutate()}
              className="rounded-lg border border-line px-2.5 py-1 text-sm text-ink-2 hover:bg-slate-100">
              {s.auth.logout}
            </button>
            <div className="flex overflow-hidden rounded-lg border border-line" role="group" aria-label="Language">
              {LANGS.map((l) => (
                <button key={l} type="button" onClick={() => setLang(l)} aria-pressed={lang === l}
                  className={`px-2.5 py-1 text-sm font-semibold ${lang === l ? "bg-brand-700 text-white" : "bg-white text-ink-2 hover:bg-slate-100"}`}>
                  {LANG_LABEL[l]}
                </button>
              ))}
            </div>
          </div>
        </div>
        <div className="bg-brand-50 px-6 py-1.5 text-center text-xs text-brand-900">{s.banner}</div>
      </header>
      <main className="mx-auto max-w-7xl px-6 py-6">
        <Outlet />
      </main>
    </div>
  );
}
