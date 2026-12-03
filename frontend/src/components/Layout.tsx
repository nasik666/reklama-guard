import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BarChart3, ChevronDown, LogOut, Network, Newspaper, Radio, ShieldCheck, Sparkles, Tv, Users } from "lucide-react";
import { NavLink, Outlet } from "react-router";
import { api } from "../api";
import { LANG_LABEL, type Lang } from "../i18n";
import { useMe, useSession, useStrings } from "../session";

const LANGS: Lang[] = ["ru", "uz", "uzc"];

function initials(name: string) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join("") || "?";
}

export function Layout() {
  const s = useStrings();
  const { lang, setLang } = useSession();
  const me = useMe().data;
  const qc = useQueryClient();
  const logout = useMutation({ mutationFn: api.logout, onSuccess: () => qc.clear() });
  // счётчик у «Ленты»: сколько найдено и ещё не разобрано
  const counts = useQuery({
    queryKey: ["feed-counts"],
    queryFn: () => api.feed({ tab: "found", limit: 1 }).then((f) => f.counts),
    refetchInterval: 60_000,
  });
  // справочник категорий нужен почти везде — грузим сразу, чтобы вместо названий не мелькали коды
  useQuery({ queryKey: ["categories"], queryFn: api.categories, staleTime: Infinity });
  const chief = me?.role === "chief";
  const nav = [
    { to: "/", label: s.nav.feed, icon: Newspaper, end: true, badge: counts.data?.found },
    { to: "/dashboard", label: s.nav.dashboard, icon: BarChart3 },
    { to: "/links", label: s.nav.links, icon: Network },
    { to: "/tv", label: s.nav.tv, icon: Tv },
    { to: "/sources", label: s.nav.sources, icon: Radio },
    ...(chief ? [{ to: "/users", label: s.nav.users, icon: Users }] : []),
  ];
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 flex h-screen w-16 shrink-0 flex-col bg-nav text-nav-text lg:w-60">
        <div className="flex items-center gap-2.5 px-4 py-5 lg:px-5">
          <ShieldCheck className="h-7 w-7 shrink-0 text-[#3ddc97]" strokeWidth={2.2} aria-hidden />
          <span className="hidden text-[17px] font-bold tracking-tight text-white lg:inline">Reklama Guard</span>
        </div>
        <div className="hidden px-5 pb-2 pt-3 text-xs font-medium uppercase tracking-wider text-nav-text/60 lg:block">
          {s.nav.section}
        </div>
        <nav className="flex flex-col gap-1 px-2 lg:px-3">
          {nav.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.end}
              title={n.label}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors ${
                  isActive ? "bg-brand-500 text-white shadow-sm" : "hover:bg-nav-2 hover:text-white"
                }`
              }
            >
              <n.icon className="h-[18px] w-[18px] shrink-0" aria-hidden />
              <span className="hidden flex-1 lg:inline">{n.label}</span>
              {n.badge !== undefined && (
                <span className="tabular hidden rounded-full bg-white/15 px-2 py-0.5 text-xs font-semibold text-white lg:inline">
                  {n.badge.toLocaleString("ru-RU")}
                </span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto border-t border-white/10 p-3">
          {me && (
            <div className="flex items-center gap-3 rounded-xl px-2 py-2">
              <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-brand-500 text-sm font-semibold text-white">
                {initials(me.full_name)}
              </span>
              <div className="hidden min-w-0 flex-1 leading-tight lg:block">
                <div className="truncate text-sm font-semibold text-white">{me.full_name}</div>
                <div className="truncate text-xs text-nav-text/70">{s.auth.role[me.role]}</div>
              </div>
              <button type="button" onClick={() => logout.mutate()} title={s.auth.logout} aria-label={s.auth.logout}
                className="hidden rounded-lg p-1.5 hover:bg-nav-2 hover:text-white lg:block">
                <LogOut className="h-4 w-4" aria-hidden />
              </button>
            </div>
          )}
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-line bg-white/85 px-6 py-2.5 backdrop-blur lg:px-8">
          <p className="hidden text-xs text-ink-2 md:block">{s.banner}</p>
          <div className="ml-auto flex items-center gap-2">
            {me && (
              <span className="tabular inline-flex items-center gap-1.5 rounded-full bg-violet-bg px-3 py-1 text-xs font-medium text-violet"
                title={s.feed.ai(me.ai_used_today, me.ai_daily_limit)}>
                <Sparkles className="h-3.5 w-3.5" aria-hidden />
                {me.ai_used_today} / {me.ai_daily_limit}
              </span>
            )}
            <label className="relative">
              <span className="sr-only">Language</span>
              <select value={lang} onChange={(e) => setLang(e.target.value as Lang)}
                className="appearance-none rounded-lg border border-line bg-white py-1.5 pl-3 pr-8 text-sm font-semibold hover:bg-slate-50">
                {LANGS.map((l) => <option key={l} value={l}>{LANG_LABEL[l]}</option>)}
              </select>
              <ChevronDown className="pointer-events-none absolute right-2 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-2" aria-hidden />
            </label>
            <button type="button" onClick={() => logout.mutate()} title={s.auth.logout} aria-label={s.auth.logout}
              className="rounded-lg border border-line p-1.5 text-ink-2 hover:bg-slate-50 lg:hidden">
              <LogOut className="h-4 w-4" aria-hidden />
            </button>
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1400px] px-6 py-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
