import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api";
import { Card, ErrorBox, HighlightedText, StatusBadge, ViolationList } from "../components/ui";
import { useStrings } from "../session";

/** Самопроверка для бизнеса: результат не сохраняется и инспекторам не виден (решение из концепции). */
export function CheckPage() {
  const s = useStrings();
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const check = useMutation({
    mutationFn: (useLlm: boolean) => (file ? api.analyzeImage(file, text, useLlm) : api.analyze(text, useLlm)),
  });
  const res = check.data;
  const empty = !text.trim() && !file;
  const real = res?.violations.filter((v) => v.status !== "clean" && v.category !== "language_requirement") ?? [];
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="space-y-4">
        <div>
          <h1 className="text-2xl font-semibold">{s.check.title}</h1>
          <p className="mt-1 text-ink-2">{s.check.subtitle}</p>
        </div>
        <Card>
          <label className="block text-sm">
            <span className="mb-1 block text-ink-2">{s.check.text}</span>
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={8}
              maxLength={10000}
              placeholder="Kuniga 500 000 so'm ishlang! Sarmoyasiz, kafolatlangan daromad…"
              className="w-full rounded-lg border border-line px-3 py-2"
            />
          </label>
          <label className="mt-3 block text-sm">
            <span className="mb-1 block text-ink-2">{s.check.image}</span>
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="text-sm"
            />
          </label>
          {file && <p className="mt-1 text-xs text-[#9a6a00]">▲ {s.check.imageNeedsAi}</p>}
          <div className="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              disabled={empty || check.isPending}
              onClick={() => check.mutate(false)}
              className="rounded-lg border border-line bg-white px-4 py-2 text-sm font-semibold hover:bg-slate-50 disabled:opacity-50"
            >
              {s.check.quick}
            </button>
            <button
              type="button"
              disabled={empty || check.isPending}
              onClick={() => check.mutate(true)}
              className="rounded-lg bg-brand-700 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-800 disabled:opacity-50"
            >
              {s.check.deep}
            </button>
            {check.isPending && <span className="self-center text-sm text-ink-2">{s.common.loading}</span>}
          </div>
          <p className="mt-4 text-xs text-ink-2">{s.check.disclaimer}</p>
        </Card>
      </div>

      <div className="space-y-4 lg:pt-16">
        {check.error && <ErrorBox error={check.error} />}
        {res && (
          <>
            <Card
              right={<span className="tabular text-xs text-ink-2">{s.check.latency(res.latency_ms)}</span>}
              title={
                <span className="flex items-center gap-3">
                  <StatusBadge status={res.status} size="lg" />
                  <span className="tabular text-sm font-normal text-ink-2">
                    {s.common.risk} {Math.round(res.risk_score * 100)}%
                  </span>
                </span>
              }
            >
              {res.own_seller_page && <p className="mb-3 rounded-lg bg-warn-bg px-3 py-2 text-sm">▲ {s.card.ownPage}</p>}
              {res.summary && <p className="mb-3 text-[15px]">{res.summary}</p>}
              <HighlightedText text={res.text} result={res} />
            </Card>
            <Card title={s.card.violations}>
              {real.length === 0 ? (
                <p className="text-sm text-ink-2">{s.check.noViolations}</p>
              ) : (
                <ViolationList violations={res.violations} />
              )}
              {Object.keys(res.errors).length > 0 && (
                <p className="mt-3 text-sm text-[#9a6a00]">▲ {Object.values(res.errors).join("; ")}</p>
              )}
            </Card>
          </>
        )}
      </div>
    </div>
  );
}
