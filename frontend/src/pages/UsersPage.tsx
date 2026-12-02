import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, type Role } from "../api";
import { Card, ErrorBox, Loading } from "../components/ui";
import { fmtDate, useIsChief, useMe, useStrings } from "../session";

export function UsersPage() {
  const s = useStrings();
  const chief = useIsChief();
  const me = useMe().data;
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["users"], queryFn: api.users, enabled: chief });
  const refresh = () => void qc.invalidateQueries({ queryKey: ["users"] });
  const [form, setForm] = useState({ username: "", full_name: "", role: "inspector" as Role, password: "" });
  const add = useMutation({
    mutationFn: () => api.addUser(form),
    onSuccess: () => {
      setForm({ username: "", full_name: "", role: "inspector", password: "" });
      refresh();
    },
  });
  const update = useMutation({
    mutationFn: (v: { id: number; body: { active?: boolean; role?: Role; password?: string } }) => api.updateUser(v.id, v.body),
    onSuccess: refresh,
  });
  if (!chief) return <p className="text-ink-2">403</p>;
  const field = "rounded-lg border border-line px-3 py-1.5";
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">{s.users.title}</h1>
      <Card>
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
          <label className="text-sm"><span className="mb-1 block text-ink-2">{s.users.username}</span>
            <input value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} className={`${field} w-36`} autoComplete="off" />
          </label>
          <label className="flex-1 text-sm"><span className="mb-1 block text-ink-2">{s.users.fullName}</span>
            <input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className={`${field} w-full`} />
          </label>
          <label className="text-sm"><span className="mb-1 block text-ink-2">{s.users.role}</span>
            <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })} className={`${field} bg-white`}>
              <option value="inspector">{s.auth.role.inspector}</option>
              <option value="chief">{s.auth.role.chief}</option>
            </select>
          </label>
          <label className="text-sm"><span className="mb-1 block text-ink-2">{s.users.password}</span>
            <input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} className={`${field} w-44`} autoComplete="new-password" />
          </label>
          <button type="submit" disabled={add.isPending || !form.username || !form.full_name || form.password.length < 8}
            className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-800 disabled:opacity-50">
            {s.users.add}
          </button>
        </form>
        {add.error && <div className="mt-3"><ErrorBox error={add.error} /></div>}
      </Card>
      {list.isPending && <Loading />}
      {list.error && <ErrorBox error={list.error} />}
      {update.error && <ErrorBox error={update.error} />}
      {list.data && (
        <Card>
          <table className="w-full text-left text-sm">
            <thead className="text-ink-2">
              <tr>
                <th className="py-1.5 font-normal">{s.users.fullName}</th>
                <th className="py-1.5 font-normal">{s.users.username}</th>
                <th className="py-1.5 font-normal">{s.users.role}</th>
                <th className="py-1.5 font-normal">{s.users.created}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {list.data.map((u) => {
                const self = u.id === me?.id;
                return (
                  <tr key={u.id} className={`border-t border-line ${u.active ? "" : "opacity-50"}`}>
                    <td className="py-2 font-medium">{u.full_name}{self && <span className="ml-1 text-xs text-ink-2">({s.users.you})</span>}</td>
                    <td className="py-2 font-mono text-xs">{u.username}</td>
                    <td className="py-2">{s.auth.role[u.role]}{!u.active && ` · ${s.users.disabled}`}</td>
                    <td className="py-2 text-ink-2">{fmtDate(u.created_at)}</td>
                    <td className="py-2 text-right whitespace-nowrap">
                      <button type="button" className="rounded-md px-2 py-1 text-brand-800 hover:bg-brand-50"
                        onClick={() => {
                          const pw = window.prompt(s.users.newPassword);
                          if (pw && pw.length >= 8) update.mutate({ id: u.id, body: { password: pw } });
                          else if (pw) window.alert(s.users.password); // «Пароль (от 8 символов)»
                        }}>{s.users.resetPassword}</button>
                      {!self && (
                        <>
                          <button type="button" className="rounded-md px-2 py-1 text-ink-2 hover:bg-slate-100"
                            onClick={() => update.mutate({ id: u.id, body: { role: u.role === "chief" ? "inspector" : "chief" } })}>
                            {u.role === "chief" ? s.users.makeInspector : s.users.makeChief}
                          </button>
                          <button type="button" className={`rounded-md px-2 py-1 ${u.active ? "text-crit hover:bg-crit-bg" : "text-ink-2 hover:bg-slate-100"}`}
                            onClick={() => update.mutate({ id: u.id, body: { active: !u.active } })}>
                            {u.active ? s.users.disable : s.users.enable}
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
