import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronRight, RotateCcw, Scale, Sparkles, X } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, type CaseCard } from "../api";
import {
  Card,
  DraftText,
  ErrorBox,
  HighlightedText,
  Loading,
  MediaView,
  RiskPill,
  StateBadge,
  StatusBadge,
  ViolationList,
} from "../components/ui";
import { latToCyr } from "../i18n";
import { fmtDate, fmtDateTime, useCategoryName, useIsChief, useSession, useStrings } from "../session";

function DeleteCase({ id }: { id: number }) {
  const s = useStrings();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [reason, setReason] = useState("spam");
  const del = useMutation({
    mutationFn: () => api.deleteCase(id, reason),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["cases"] });
      void qc.invalidateQueries({ queryKey: ["stats"] });
      navigate("/");
    },
  });
  return (
    <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3">
      <select value={reason} onChange={(e) => setReason(e.target.value)} className="rounded-lg border border-line bg-white px-2 py-1.5 text-sm">
        {Object.entries(s.card.deleteReason).map(([k, v]) => (
          <option key={k} value={k}>{v}</option>
        ))}
      </select>
      <button
        type="button"
        disabled={del.isPending}
        onClick={() => window.confirm(s.card.deleteConfirm) && del.mutate()}
        className="rounded-lg px-3 py-1.5 text-sm text-crit hover:bg-crit-bg disabled:opacity-50"
      >
        {s.card.delete}
      </button>
      {del.error && <ErrorBox error={del.error} />}
    </div>
  );
}

function DecisionPanel({ card }: { card: CaseCard }) {
  const s = useStrings();
  const name = useCategoryName();
  const chief = useIsChief();
  const qc = useQueryClient();
  const c = card.case;
  const initial = c.final_categories ?? c.categories;
  const [cats, setCats] = useState<string[]>(initial);
  const [note, setNote] = useState("");
  const candidates = [...new Set([...c.categories, ...(card.analysis?.violations.map((v) => v.category) ?? [])])].filter(
    (x) => x !== "language_requirement",
  );
  const decide = useMutation({
    mutationFn: (action: string) =>
      api.decide(c.id, {
        action,
        note: note.trim() || undefined,
        categories: action === "confirm" ? cats : undefined,
      }),
    onSuccess: () => {
      setNote("");
      void qc.invalidateQueries({ queryKey: ["case", c.id] });
      void qc.invalidateQueries({ queryKey: ["cases"] });
      void qc.invalidateQueries({ queryKey: ["stats"] });
    },
  });
  const btn = "inline-flex w-full items-center justify-center gap-2 rounded-xl px-3 py-2.5 text-sm font-semibold disabled:opacity-50";
  return (
    <Card title={s.card.decision} right={<StateBadge state={c.state} />}>
      {c.decided_by && (
        <p className="mb-3 text-sm text-ink-2">
          {s.card.decidedBy(c.decided_by, fmtDateTime(c.decided_at))}
          {c.decision_note ? ` — «${c.decision_note}»` : ""}
        </p>
      )}
      <fieldset className="mb-3">
        <legend className="mb-1.5 text-sm text-ink-2">{s.card.categories}</legend>
        <div className="space-y-1">
          {candidates.map((id) => (
            <label key={id} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={cats.includes(id)}
                onChange={(e) => setCats(e.target.checked ? [...cats, id] : cats.filter((x) => x !== id))}
              />
              {name(id)}
            </label>
          ))}
        </div>
      </fieldset>
      <label className="mb-3 block text-sm">
        <span className="mb-1 block text-ink-2">{s.card.note}</span>
        <textarea
          value={note}
          onChange={(e) => setNote(e.target.value)}
          rows={2}
          maxLength={2000}
          className="w-full rounded-lg border border-line px-3 py-2"
        />
      </label>
      <div className="flex flex-col gap-2">
        {c.state !== "confirmed" && (
          <button
            type="button"
            disabled={decide.isPending || cats.length === 0}
            onClick={() => decide.mutate("confirm")}
            className={`${btn} bg-crit text-white hover:brightness-95`}
          >
            <Check className="h-4 w-4" aria-hidden />
            {s.card.confirm}
          </button>
        )}
        {c.state !== "rejected" && (
          <button
            type="button"
            disabled={decide.isPending}
            onClick={() => decide.mutate("reject")}
            className={`${btn} border border-crit/40 bg-white text-crit hover:bg-crit-bg`}
          >
            <X className="h-4 w-4" aria-hidden />
            {s.card.reject}
          </button>
        )}
        {c.state !== "expert" && (
          <button
            type="button"
            disabled={decide.isPending}
            onClick={() => decide.mutate("expert")}
            className={`${btn} border border-brand-500/50 bg-white text-brand-700 hover:bg-brand-50`}
          >
            <Scale className="h-4 w-4" aria-hidden />
            {s.card.expert}
          </button>
        )}
        {c.state !== "new" && (
          <button
            type="button"
            disabled={decide.isPending}
            onClick={() => decide.mutate("reopen")}
            className={`${btn} text-brand-700 hover:bg-brand-50`}
          >
            <RotateCcw className="h-4 w-4" aria-hidden />
            {s.card.reopen}
          </button>
        )}
      </div>
      {decide.error && <div className="mt-3"><ErrorBox error={decide.error} /></div>}
      {chief && <DeleteCase id={c.id} />}
    </Card>
  );
}

function WarningPanel({ card }: { card: CaseCard }) {
  const s = useStrings();
  const { lang: uiLang } = useSession();
  const qc = useQueryClient();
  const [lang, setLang] = useState<"uz" | "ru">(uiLang === "ru" ? "ru" : "uz");
  const [copied, setCopied] = useState<number | null>(null);
  const gen = useMutation({
    mutationFn: () => api.warning(card.case.id, lang),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["case", card.case.id] }),
  });
  const confirmed = card.case.state === "confirmed";
  const latest = card.warnings[0];
  const copy = async (id: number, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopied(id);
    setTimeout(() => setCopied(null), 1500);
  };
  return (
    <Card title={s.card.warning}>
      {!confirmed && <p className="text-sm text-ink-2">{s.card.warningHint}</p>}
      {confirmed && (
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={lang}
            onChange={(e) => setLang(e.target.value as "uz" | "ru")}
            className="rounded-lg border border-line bg-white px-2 py-1.5 text-sm"
          >
            <option value="uz">O'zbekcha</option>
            <option value="ru">Русский</option>
          </select>
          <button
            type="button"
            disabled={gen.isPending}
            onClick={() => gen.mutate()}
            className="rounded-lg bg-brand-700 px-3 py-2 text-sm font-semibold text-white hover:bg-brand-800 disabled:opacity-50"
          >
            {s.card.generate}
          </button>
          {gen.isPending && <span className="text-sm text-ink-2">{s.card.generating}</span>}
        </div>
      )}
      {gen.error && <div className="mt-3"><ErrorBox error={gen.error} /></div>}
      {latest && (
        <div className="mt-4 rounded-lg border border-line bg-slate-50 p-4">
          <div className="mb-2 flex items-center justify-between gap-2 text-xs text-ink-2">
            <span>
              {latest.lang.toUpperCase()} · {fmtDateTime(latest.created_at)} · {latest.created_by} · {latest.model}
            </span>
            <button
              type="button"
              onClick={() => void copy(latest.id, latest.text)}
              className="rounded-md border border-line bg-white px-2 py-1 text-ink hover:bg-slate-100"
            >
              {copied === latest.id ? s.common.copied : s.common.copy}
            </button>
          </div>
          <DraftText text={latest.text} />
        </div>
      )}
    </Card>
  );
}

export function CasePage() {
  const { id } = useParams();
  const caseId = Number(id);
  const s = useStrings();
  const q = useQuery({ queryKey: ["case", caseId], queryFn: () => api.case(caseId), enabled: Number.isFinite(caseId) });
  // интерфейс на узбекском — вывод AI-юриста в переводе (Haiku, кэш на сервере); ЎЗ — транслитерация латиницы
  const { lang } = useSession();
  const translate = lang !== "ru" && !!q.data?.analysis?.summary;
  const tr = useQuery({
    queryKey: ["translation", caseId, q.data?.case.analysis_id, "uz"],
    queryFn: () => api.translation(caseId, "uz"),
    enabled: translate,
    staleTime: Infinity,
    retry: false,
  });
  const [showOriginal, setShowOriginal] = useState(false);
  const conv = (t: string) => (lang === "uzc" ? latToCyr(t) : t);
  if (q.isPending) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const card = q.data;
  const { case: c, post, analysis, analysis_meta: meta } = card;

  return (
    <div className="space-y-4">
      <nav className="flex items-center gap-1.5 text-sm text-ink-2" aria-label="breadcrumb">
        <Link to="/" className="hover:text-ink hover:underline">{s.nav.feed}</Link>
        <ChevronRight className="h-3.5 w-3.5" aria-hidden />
        <span className="text-ink">{s.card.title(c.id)}</span>
      </nav>
      <div>
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-bold tracking-tight">{s.card.title(c.id)}</h1>
          {analysis && <StatusBadge status={analysis.status} size="lg" />}
          <StateBadge state={c.state} />
        </div>
        <p className="mt-1 text-sm text-ink-2">
          {[c.origin === "complaint" ? `${s.origin.complaint} (${s.common.complaints(c.complaints)})` : post.source === "telegram" ? "Telegram" : post.source,
            post.channel ? `@${post.channel}` : null, post.date ? fmtDateTime(post.date) : null, post.views ? s.common.views(post.views) : null]
            .filter(Boolean).join(" · ")}
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="space-y-4">
          <Card
            title={s.card.post}
            right={
              post.url ? (
                <a href={post.url} target="_blank" rel="noreferrer noopener" className="text-sm text-brand-800 hover:underline">
                  {s.common.openOriginal} ↗
                </a>
              ) : undefined
            }
          >
            {(post.channel || post.source || post.date) && (
              <p className="mb-3 text-xs text-ink-2">
                {[post.channel ? `@${post.channel}` : post.source, post.date ? fmtDate(post.date) : null,
                  post.views ? s.common.views(post.views) : null]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            )}
            {(post.media_kind || post.has_video) && <p className="mb-2 text-xs text-ink-2">▸ {s.card.mediaText}</p>}
            {/* текст разбора = подпись + распознанное с картинки и речь из видео; позиции цитат посчитаны по нему */}
            <HighlightedText text={analysis?.text || post.text} result={analysis} />
          </Card>

          {[
            post.media_kind ? { kind: post.media_kind, src: api.mediaUrl(c.id) } : null,
            post.has_video ? { kind: "video" as const, src: api.mediaUrl(c.id, "video") } : null,
          ]
            .filter((m) => m !== null)
            .map((m) => (
              <Card
                key={m.src}
                title={s.card.media[m.kind]}
                right={
                  <a href={m.src} target="_blank" rel="noreferrer noopener" className="text-sm text-brand-800 hover:underline">
                    {s.card.openFile} ↗
                  </a>
                }
              >
                <MediaView
                  key={`${c.id}-${m.src}`}
                  src={m.src}
                  kind={m.kind}
                  // скрываем и то, что AI-юрист не смотрел (LLM выключен или отказался анализировать контент)
                  hidden={!!analysis?.sensitive_content || !analysis?.layers_used.includes("llm")}
                />
              </Card>
            ))}

          {analysis?.summary && (
            <Card title={<span className="inline-flex items-center gap-2"><Sparkles className="h-4 w-4 text-violet" aria-hidden />{s.card.aiVerdict}</span>}>
              {analysis.is_ad === false && <p className="mb-2 text-sm font-medium">{s.card.notAd}</p>}
              {analysis.own_seller_page && (
                <p className="mb-2 rounded-lg bg-warn-bg px-3 py-2 text-sm">▲ {s.card.ownPage}</p>
              )}
              <p className="text-[15px]">{showOriginal || !tr.data ? analysis.summary : conv(tr.data.summary)}</p>
              {translate && (
                <p className="mt-2 flex flex-wrap items-center gap-2 text-xs text-ink-2">
                  {tr.isPending && <span>{s.card.translating}</span>}
                  {tr.data && !showOriginal && <span>✦ {s.card.autoTranslated}</span>}
                  {tr.data && (
                    <button type="button" onClick={() => setShowOriginal(!showOriginal)} className="text-brand-700 hover:underline">
                      {showOriginal ? s.card.showTranslation : s.card.showOriginal}
                    </button>
                  )}
                </p>
              )}
            </Card>
          )}

          {analysis && (
            <Card title={s.card.violations}>
              <ViolationList violations={analysis.violations}
                explanations={tr.data && !showOriginal
                  ? Object.fromEntries(Object.entries(tr.data.explanations).map(([k, v]) => [k, conv(v)])) : undefined} />
              {Object.keys(analysis.errors).length > 0 && (
                <p className="mt-3 text-sm text-[#9a6a00]">
                  ▲ {s.card.errors}: {Object.values(analysis.errors).join("; ")}
                </p>
              )}
            </Card>
          )}

          <WarningPanel card={card} />
        </div>

        <div className="space-y-4">
          <Card title={s.card.checkStatus}>
            <dl className="grid grid-cols-[auto_1fr] items-center gap-x-4 gap-y-2 text-sm">
              <dt className="text-ink-2">{s.card.aiVerdictShort}</dt>
              <dd>{analysis ? <StatusBadge status={analysis.status} /> : "—"}</dd>
              <dt className="text-ink-2">{s.common.risk}</dt>
              <dd><RiskPill risk={c.risk_score} /></dd>
              <dt className="text-ink-2">{s.common.priority}</dt>
              <dd className="tabular font-semibold">{Math.round(c.priority)}</dd>
              {meta && <>
                <dt className="text-ink-2">{s.card.model}</dt>
                <dd>{meta.llm_model ?? "—"}</dd>
                <dt className="text-ink-2">{s.card.analyzedAt}</dt>
                <dd>{fmtDateTime(meta.created_at)}</dd>
                <dt className="text-ink-2">{s.card.lawVersion}</dt>
                <dd className="truncate font-mono text-xs" title={meta.law_version}>{meta.law_version}</dd>
              </>}
            </dl>
          </Card>

          <DecisionPanel key={`${c.id}-${c.state}`} card={card} />

          <Card title={s.card.contacts}>
            {card.entities.length === 0 && <p className="text-sm text-ink-2">{s.card.contactsEmpty}</p>}
            <ul className="space-y-3">
              {card.entities.map((e) => (
                <li key={`${e.kind}:${e.value}`} className="text-sm">
                  <div className="font-medium">
                    {e.raw}{" "}
                    {e.related.length > 0 && <span className="font-normal text-crit">· {s.card.alsoIn(e.related.length)}</span>}
                  </div>
                  <ul className="mt-1 space-y-0.5 text-ink-2">
                    {e.related.slice(0, 6).map((r) => (
                      <li key={r.post_id}>
                        {r.channel ? `@${r.channel}` : "—"} · {fmtDate(r.date)}
                        {r.case_id && (
                          <>
                            {" · "}
                            <Link to={`/cases/${r.case_id}`} className="text-brand-800 hover:underline">
                              {s.card.title(r.case_id)}
                            </Link>
                          </>
                        )}
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          </Card>

          {card.same_text.length > 0 && (
            <Card title={s.card.sameText}>
              <ul className="space-y-1 text-sm">
                {card.same_text.map((r) => (
                  <li key={r.post_id}>
                    {r.channel ? `@${r.channel}` : "—"} · {fmtDate(r.date)}
                    {r.case_id && (
                      <>
                        {" · "}
                        <Link to={`/cases/${r.case_id}`} className="text-brand-800 hover:underline">
                          {s.card.title(r.case_id)}
                        </Link>
                      </>
                    )}
                  </li>
                ))}
              </ul>
            </Card>
          )}

          <Card title={s.card.audit}>
            <ol className="space-y-2 text-sm">
              {card.audit.map((a) => (
                <li key={a.id} className="border-l-2 border-line pl-3">
                  <div>{s.audit[a.action] ?? a.action}</div>
                  <div className="text-xs text-ink-2">
                    {fmtDateTime(a.ts)} · {a.actor ?? "—"}
                    {typeof a.details?.note === "string" && a.details.note ? ` · «${a.details.note}»` : ""}
                  </div>
                </li>
              ))}
            </ol>
          </Card>
        </div>
      </div>
    </div>
  );
}
