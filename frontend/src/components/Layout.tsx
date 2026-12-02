import { NavLink, Outlet } from "react-router";
import { LANG_LABEL, type Lang } from "../i18n";
import { useSession, useStrings } from "../session";

const LANGS: Lang[] = ["ru", "uz", "uzc"];

export function Layout() {
  const s = useStrings();
  const { lang, setLang, inspector, setInspector } = useSession();
  const nav = [
    { to: "/", label: s.nav.queue, end: true },
    { to: "/dashboard", label: s.nav.dashboard },
    { to: "/links", label: s.nav.links },
    { to: "/check", label: s.nav.check },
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
            <label className="flex items-center gap-2 text-sm text-ink-2">
              {s.inspector.label}
              <input
                value={inspector}
                onChange={(e) => setInspector(e.target.value)}
                placeholder={s.inspector.placeholder}
                maxLength={100}
                className="w-36 rounded-lg border border-line px-2 py-1 text-ink"
              />
            </label>
            <div className="flex overflow-hidden rounded-lg border border-line" role="group" aria-label="Language">
              {LANGS.map((l) => (
                <button
                  key={l}
                  type="button"
                  onClick={() => setLang(l)}
                  aria-pressed={lang === l}
                  className={`px-2.5 py-1 text-sm font-semibold ${
                    lang === l ? "bg-brand-700 text-white" : "bg-white text-ink-2 hover:bg-slate-100"
                  }`}
                >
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
