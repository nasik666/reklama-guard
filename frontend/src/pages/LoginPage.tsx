import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { useState } from "react";
import { api, ApiError } from "../api";
import { LANG_LABEL, type Lang } from "../i18n";
import { useSession, useStrings } from "../session";

export function LoginPage() {
  const s = useStrings();
  const { lang, setLang } = useSession();
  const qc = useQueryClient();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const login = useMutation({
    mutationFn: () => api.login(username.trim(), password),
    onSuccess: () => {
      setPassword("");
      void qc.invalidateQueries();
    },
  });
  const err = login.error instanceof ApiError ? (login.error.status === 429 ? s.auth.tooMany : s.auth.wrong) : null;
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-[#0f1e43] via-[#163a7a] to-[#257de0] px-4">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          login.mutate();
        }}
        className="w-full max-w-sm space-y-4 rounded-2xl border border-line bg-white p-7 shadow-xl shadow-brand-900/10"
      >
        <div className="flex items-start justify-between">
          <div className="flex items-center gap-2.5">
            <span className="grid h-10 w-10 place-items-center rounded-xl bg-nav"><ShieldCheck className="h-6 w-6 text-[#3ddc97]" aria-hidden /></span>
            <div>
              <div className="text-lg font-bold tracking-tight">Reklama Guard</div>
              <div className="text-sm text-ink-2">{s.auth.title}</div>
            </div>
          </div>
          <div className="flex overflow-hidden rounded-lg border border-line text-xs">
            {(["ru", "uz", "uzc"] as Lang[]).map((l) => (
              <button key={l} type="button" onClick={() => setLang(l)} aria-pressed={lang === l}
                className={`px-2 py-1 font-semibold ${lang === l ? "bg-brand-500 text-white" : "text-ink-2"}`}>
                {LANG_LABEL[l]}
              </button>
            ))}
          </div>
        </div>
        <label className="block text-sm">
          <span className="mb-1 block text-ink-2">{s.auth.username}</span>
          <input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" autoFocus
            className="w-full rounded-lg border border-line px-3 py-2" />
        </label>
        <label className="block text-sm">
          <span className="mb-1 block text-ink-2">{s.auth.password}</span>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password"
            className="w-full rounded-lg border border-line px-3 py-2" />
        </label>
        {err && <p className="rounded-lg bg-crit-bg px-3 py-2 text-sm">{err}</p>}
        <button type="submit" disabled={!username || !password || login.isPending}
          className="w-full rounded-xl bg-brand-500 py-2.5 font-semibold text-white hover:bg-brand-600 disabled:opacity-50">
          {s.auth.submit}
        </button>
      </form>
    </div>
  );
}
