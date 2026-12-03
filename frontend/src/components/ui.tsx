import { useState, type ReactNode } from "react";
import type { AnalysisResult, CaseState, Layer, Status, Violation } from "../api";
import { useCategoryName, useStrings } from "../session";

// Статус всегда = значок + подпись + цвет (цвет никогда не несёт смысл один).
const STATUS_STYLE: Record<Status, { icon: string; cls: string }> = {
  violation: { icon: "●", cls: "bg-crit-bg text-ink ring-crit/40 [&>i]:text-crit" },
  review: { icon: "▲", cls: "bg-warn-bg text-ink ring-warn/60 [&>i]:text-[#9a6a00]" },
  clean: { icon: "✓", cls: "bg-good-bg text-ink ring-good/40 [&>i]:text-good-text" },
};

export function StatusBadge({ status, size = "sm" }: { status: Status; size?: "sm" | "lg" }) {
  const s = useStrings();
  const st = STATUS_STYLE[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 font-medium ring-1 ${st.cls} ${
        size === "lg" ? "text-base" : "text-xs"
      }`}
    >
      <i className="not-italic" aria-hidden>
        {st.icon}
      </i>
      {s.status[status]}
    </span>
  );
}

const STATE_CLS: Record<CaseState, string> = {
  new: "bg-brand-50 text-brand-800 ring-brand-100",
  confirmed: "bg-crit-bg text-ink ring-crit/40",
  rejected: "bg-slate-100 text-ink-2 ring-slate-200",
  expert: "bg-violet-50 text-violet-900 ring-violet-200",
};

export function StateBadge({ state }: { state: CaseState }) {
  const s = useStrings();
  return (
    <span className={`inline-flex rounded-md px-2 py-0.5 text-xs font-medium ring-1 ${STATE_CLS[state]}`}>
      {s.state[state]}
    </span>
  );
}

export function CategoryChips({ ids }: { ids: string[] }) {
  const name = useCategoryName();
  return (
    <span className="flex flex-wrap gap-1.5">
      {ids.map((id) => (
        <span key={id} className="rounded-md bg-slate-100 px-2 py-0.5 text-xs text-ink">
          {name(id)}
        </span>
      ))}
    </span>
  );
}

export function Card({ title, children, right }: { title?: ReactNode; children: ReactNode; right?: ReactNode }) {
  return (
    <section className="rounded-2xl border border-line bg-white p-5 shadow-[0_1px_2px_rgba(16,24,40,0.04)]">
      {(title || right) && (
        <div className="mb-3 flex items-center justify-between gap-3">
          {title && <h2 className="text-base font-semibold">{title}</h2>}
          {right}
        </div>
      )}
      {children}
    </section>
  );
}

export function Loading() {
  return <p className="text-ink-2">{useStrings().common.loading}</p>;
}

export function ErrorBox({ error }: { error: unknown }) {
  const s = useStrings();
  return (
    <p className="rounded-lg bg-crit-bg px-4 py-3 text-sm">
      {s.common.error}
      {error instanceof Error && error.message ? `: ${error.message}` : ""}
    </p>
  );
}

/** Текст рекламы с подсветкой цитат-доказательств (позиции в исходном тексте). */
export function HighlightedText({ text, result }: { text: string; result: AnalysisResult | null }) {
  const name = useCategoryName();
  const spans: { s: number; e: number; cat: string; status: Status }[] = [];
  for (const v of result?.violations ?? []) {
    if (v.status === "clean" || v.category === "language_requirement") continue;
    for (const ev of v.evidence) {
      if (ev.in_text === "original" && ev.start !== null && ev.end !== null && ev.end > ev.start) {
        spans.push({ s: ev.start, e: ev.end, cat: v.category, status: v.status });
      }
    }
  }
  spans.sort((a, b) => a.s - b.s || b.e - a.e);
  // позиции посчитаны в Python по символам (code points); в JS эмодзи занимают 2 единицы UTF-16,
  // поэтому режем по массиву символов, иначе подсветка съезжает после каждого эмодзи
  const chars = Array.from(text);
  const cut = (a: number, b?: number) => chars.slice(a, b).join("");
  const out: ReactNode[] = [];
  let pos = 0;
  for (const sp of spans) {
    if (sp.s < pos) continue; // пересечения пропускаем
    out.push(cut(pos, sp.s));
    out.push(
      <mark
        key={`${sp.s}-${sp.cat}`}
        title={name(sp.cat)}
        className={`rounded px-0.5 text-ink ${sp.status === "violation" ? "bg-[#fbd0d0]" : "bg-[#ffe7a3]"}`}
      >
        {cut(sp.s, sp.e)}
      </mark>,
    );
    pos = sp.e;
  }
  out.push(cut(pos));
  return <div className="whitespace-pre-wrap break-words text-[15px] leading-relaxed">{out}</div>;
}

const LAYERS: Layer[] = ["rules", "ml", "llm"];

/** explanations — пояснения по категориям на языке интерфейса (перевод), иначе оригинал AI-юриста. */
export function ViolationList({ violations, explanations }: { violations: Violation[]; explanations?: Record<string, string> }) {
  const s = useStrings();
  const name = useCategoryName();
  const shown = violations.filter((v) => v.status !== "clean");
  return (
    <ul className="divide-y divide-line">
      {shown.map((v) => {
        const quotes = [...new Set(v.evidence.filter((e) => e.quote && e.source !== "ml").map((e) => e.quote))].slice(0, 4);
        return (
          <li key={v.category} className="py-3 first:pt-0 last:pb-0">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge status={v.status} />
              <span className="font-medium">{name(v.category)}</span>
              <span className="text-sm text-ink-2">
                {s.common.articles(v.articles)} · {Math.round(v.confidence * 100)}%
              </span>
            </div>
            {v.explanation && <p className="mt-1.5 text-sm">{explanations?.[v.category] ?? v.explanation}</p>}
            {quotes.length > 0 && (
              <p className="mt-1.5 text-sm text-ink-2">
                {s.card.evidence}: {quotes.map((q) => `«${q}»`).join(" · ")}
              </p>
            )}
            <p className="tabular mt-1 text-xs text-ink-2">
              {s.card.layers}:{" "}
              {LAYERS.filter((l) => v.layer_scores[l] !== undefined)
                .map((l) => `${s.layer[l]} ${v.layer_scores[l]!.toFixed(2)}`)
                .join(" · ")}
            </p>
          </li>
        );
      })}
    </ul>
  );
}

/** Минимальный рендер черновика: **жирный**, > цитата, --- линия. Без innerHTML. */
export function DraftText({ text }: { text: string }) {
  const inline = (line: string) =>
    line.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
      part.startsWith("**") && part.endsWith("**") ? <strong key={i}>{part.slice(2, -2)}</strong> : part,
    );
  return (
    <div className="space-y-1.5 text-[15px] leading-relaxed">
      {text.split("\n").map((line, i) => {
        if (/^-{3,}\s*$/.test(line)) return <hr key={i} className="my-3 border-line" />;
        if (line.startsWith("> ")) return <blockquote key={i} className="border-l-4 border-brand-100 pl-3 italic">{inline(line.slice(2))}</blockquote>;
        if (!line.trim()) return <div key={i} className="h-2" />;
        return <p key={i}>{inline(line)}</p>;
      })}
    </div>
  );
}

/** Фото или видео. hidden: размыто до клика (чувствительный контент или файл, который AI ещё не смотрел).
 *  lazy: видео не скачивается, пока не нажали ▶ (видео Telegram качается с CDN при первом просмотре). */
export function MediaView({ src, kind, hidden, hiddenText, lazy }: {
  src: string; kind: "image" | "video"; hidden: boolean; hiddenText?: string; lazy?: boolean;
}) {
  const s = useStrings();
  const [shown, setShown] = useState(!hidden);
  const media =
    kind === "video" ? (
      <video src={src} controls={shown} preload={lazy ? "none" : "metadata"} className="max-h-[480px] w-full rounded-lg bg-black" />
    ) : (
      <img src={src} alt={s.card.media.image} className="max-h-[520px] rounded-lg border border-line object-contain" />
    );
  if (shown) return media;
  return (
    <div className="relative min-h-40 overflow-hidden rounded-lg">
      <div className="pointer-events-none blur-2xl" aria-hidden>{media}</div>
      <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-white/70 p-4 text-center">
        <p className="max-w-sm text-sm font-medium">▲ {hiddenText ?? s.card.sensitive}</p>
        <button type="button" onClick={() => setShown(true)} className="rounded-lg border border-line bg-white px-3 py-1.5 text-sm hover:bg-slate-50">
          {s.card.show}
        </button>
      </div>
    </div>
  );
}

/** Заголовок страницы: название, подзаголовок, справа — действия. */
export function PageHeader({ title, subtitle, right }: { title: ReactNode; subtitle?: ReactNode; right?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-0.5 text-sm text-ink-2">{subtitle}</p>}
      </div>
      {right}
    </div>
  );
}

export type Tone = "blue" | "crit" | "warn" | "good" | "violet" | "slate";
const TONE: Record<Tone, { tile: string; icon: string; value: string }> = {
  blue: { tile: "bg-brand-50/70", icon: "bg-brand-100 text-brand-700", value: "text-ink" },
  crit: { tile: "bg-crit-bg/70", icon: "bg-[#fbd0d0] text-crit", value: "text-[#b42324]" },
  warn: { tile: "bg-warn-bg/80", icon: "bg-[#ffe7a3] text-[#9a6a00]", value: "text-[#8a5d00]" },
  good: { tile: "bg-good-bg/80", icon: "bg-[#c9efcf] text-good-text", value: "text-good-text" },
  violet: { tile: "bg-violet-bg/70", icon: "bg-[#ddd5ff] text-violet", value: "text-ink" },
  slate: { tile: "bg-white", icon: "bg-slate-100 text-ink-2", value: "text-ink" },
};

/** Плитка показателя: иконка, крупное число, подпись. С onClick — кнопка-фильтр (active — выбрана). */
export function KpiTile({ icon: Icon, tone = "blue", value, label, hint, active, onClick }: {
  icon: React.ComponentType<{ className?: string }>; tone?: Tone; value: ReactNode; label: ReactNode; hint?: ReactNode;
  active?: boolean; onClick?: () => void;
}) {
  const t = TONE[tone];
  const body = (
    <>
      <span className={`grid h-10 w-10 shrink-0 place-items-center rounded-xl ${t.icon}`}><Icon className="h-5 w-5" /></span>
      <span className="min-w-0 text-left">
        <span className={`tabular block text-2xl font-bold leading-tight ${t.value}`}>{value}</span>
        <span className="block text-sm text-ink-2">{label}</span>
        {hint && <span className="mt-0.5 block text-xs text-ink-2">{hint}</span>}
      </span>
    </>
  );
  const cls = `flex items-center gap-3 rounded-2xl border px-4 py-3.5 ${t.tile} ${
    active ? "border-brand-500 ring-2 ring-brand-500/30" : "border-line"}`;
  return onClick ? (
    <button type="button" onClick={onClick} aria-pressed={active} className={`${cls} transition hover:border-brand-500`}>{body}</button>
  ) : (
    <div className={cls}>{body}</div>
  );
}

/** Риск в процентах: плашка цвета по уровню (значение всегда подписано числом). */
export function RiskPill({ risk }: { risk: number | null }) {
  if (risk === null || risk === undefined) return <span className="text-ink-2">—</span>;
  const pct = Math.round(risk * 100);
  const cls = pct >= 70 ? "bg-crit-bg text-[#b42324]" : pct >= 40 ? "bg-warn-bg text-[#8a5d00]" : "bg-slate-100 text-ink-2";
  return <span className={`tabular inline-flex rounded-full px-2.5 py-0.5 text-sm font-semibold ${cls}`}>{pct}%</span>;
}

/** Номера страниц: 1 … 4 5 [6] 7 8 … 22 */
function pageList(cur: number, last: number): (number | "…")[] {
  const out: (number | "…")[] = [];
  for (let p = 1; p <= last; p++) {
    if (p === 1 || p === last || Math.abs(p - cur) <= 1) out.push(p);
    else if (out[out.length - 1] !== "…") out.push("…");
  }
  return out;
}

/** Низ таблицы: «Показано 1–25 из N» · страницы · «На странице: 25». */
export function TableFooter({ page, per, total, onPage, onPer, perOptions = [20, 25, 50] }: {
  page: number; per: number; total: number; onPage: (p: number) => void; onPer?: (n: number) => void; perOptions?: number[];
}) {
  const s = useStrings();
  const pages = Math.max(1, Math.ceil(total / per));
  const btn = "tabular grid h-8 min-w-8 place-items-center rounded-lg px-2 text-sm disabled:opacity-40";
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-4 py-3 text-sm text-ink-2">
      <span className="tabular">{total > 0 ? s.feed.shown((page - 1) * per + 1, Math.min(page * per, total), total) : s.feed.found(0)}</span>
      {pages > 1 && (
        <nav aria-label={s.feed.pages} className="flex items-center gap-1">
          <button type="button" className={`${btn} border border-line bg-white hover:bg-slate-50`} disabled={page <= 1}
            onClick={() => onPage(page - 1)} aria-label={s.feed.prev}>‹</button>
          {pageList(page, pages).map((p, i) =>
            p === "…" ? <span key={`g${i}`} className="px-1">…</span> : (
              <button key={p} type="button" onClick={() => onPage(p)} aria-current={p === page ? "page" : undefined}
                className={`${btn} ${p === page ? "bg-brand-500 font-semibold text-white" : "text-ink hover:bg-slate-100"}`}>{p}</button>
            ),
          )}
          <button type="button" className={`${btn} border border-line bg-white hover:bg-slate-50`} disabled={page >= pages}
            onClick={() => onPage(page + 1)} aria-label={s.feed.next}>›</button>
        </nav>
      )}
      {onPer ? (
        <label className="flex items-center gap-2">
          {s.feed.perPage}:
          <select value={per} onChange={(e) => onPer(Number(e.target.value))}
            className="rounded-lg border border-line bg-white px-2 py-1 text-ink">
            {perOptions.map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
      ) : <span />}
    </div>
  );
}
