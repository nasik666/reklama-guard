import { useQuery } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { api, ApiError, type Category, type Me } from "./api";
import { latToCyr, STRINGS, type Lang, type Strings } from "./i18n";

interface Session {
  lang: Lang;
  setLang: (l: Lang) => void;
}

const Ctx = createContext<Session | null>(null);

function stored(key: string, fallback: string): string {
  try {
    return localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => stored("rg.lang", "ru") as Lang);
  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    localStorage.setItem("rg.lang", l);
    document.documentElement.lang = l === "ru" ? "ru" : "uz";
  }, []);
  const value = useMemo(() => ({ lang, setLang }), [lang, setLang]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession(): Session {
  const s = useContext(Ctx);
  if (!s) throw new Error("useSession outside SessionProvider");
  return s;
}

/** Кто вошёл. 401 — не вошёл (покажем страницу входа). */
export function useMe() {
  return useQuery<Me, Error>({
    queryKey: ["me"],
    queryFn: api.me,
    retry: (n, e) => !(e instanceof ApiError && e.status === 401) && n < 1,
    refetchInterval: 30_000,
  });
}

export function useIsChief(): boolean {
  return useMe().data?.role === "chief";
}

export function useStrings(): Strings {
  return STRINGS[useSession().lang];
}

/** Название категории на языке интерфейса (справочник с бэкенда). */
export function useCategoryName(): (id: string) => string {
  const { lang } = useSession();
  const { data } = useQuery({ queryKey: ["categories"], queryFn: api.categories, staleTime: Infinity });
  return useCallback(
    (id: string) => {
      const c: Category | undefined = data?.find((x) => x.id === id);
      if (!c) return id;
      return lang === "ru" ? c.name_ru : lang === "uz" ? c.name_uz : latToCyr(c.name_uz);
    },
    [data, lang],
  );
}

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso.slice(0, 10) : d.toLocaleDateString("ru-RU");
}

export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" });
}
