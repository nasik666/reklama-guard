import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronRight, Sparkles } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router";
import { api, ApiError, type PostView } from "../api";
import { Card, ErrorBox, HighlightedText, Loading, MediaView, StateBadge, StatusBadge, ViolationList } from "../components/ui";
import { fmtDate, useStrings } from "../session";

/** Баннер: эта реклама уже разбиралась (копия текста) или связана с кейсом через контакт. */
function DupBanner({ v }: { v: PostView }) {
  const s = useStrings();
  if (v.dup_case) {
    return (
      <div className="rounded-xl border border-brand-100 bg-brand-50 px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold">⧉ {s.post.dupBanner(v.dup_case.id)}</span>
          {v.dup_case.ai_status && <StatusBadge status={v.dup_case.ai_status} />}
          <StateBadge state={v.dup_case.state} />
          <Link to={`/cases/${v.dup_case.id}`} className="ml-auto rounded-lg bg-brand-700 px-3 py-1.5 text-sm font-semibold text-white hover:bg-brand-800">
            {s.post.openCase} →
          </Link>
        </div>
        <p className="mt-1 text-sm text-ink-2">{s.post.dupHint}</p>
      </div>
    );
  }
  if (v.contact_case) {
    return (
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-white px-4 py-3">
        <span className="font-medium">🔗 {s.post.contactBanner(v.contact_case.id, v.contact_case.value)}</span>
        <StateBadge state={v.contact_case.state} />
        <Link to={`/cases/${v.contact_case.id}`} className="ml-auto text-sm text-brand-800 hover:underline">
          {s.post.openCase} →
        </Link>
      </div>
    );
  }
  return null;
}

export function PostPage() {
  const s = useStrings();
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const q = useQuery({ queryKey: ["post", id], queryFn: () => api.post(id) });
  const open = useMutation({
    mutationFn: () => api.openPost(id),
    onSuccess: (r) => {
      void qc.invalidateQueries({ queryKey: ["feed"] });
      void qc.invalidateQueries({ queryKey: ["me"] });
      navigate(`/cases/${r.case_id}`);
    },
  });
  if (q.isPending) return <Loading />;
  if (q.error) return <ErrorBox error={q.error} />;
  const v = q.data;
  const p = v.post;
  const prelimShown = v.prelim?.violations.filter((x) => x.status !== "clean" && x.category !== "language_requirement") ?? [];
  const media = [
    p.media_kind ? { kind: p.media_kind, src: api.postMediaUrl(p.id) } : null,
    p.has_video ? { kind: "video" as const, src: api.postMediaUrl(p.id, "video") } : null,
  ].filter((m) => m !== null);
  const limitHit = open.error instanceof ApiError && open.error.status === 429;

  return (
    <div className="space-y-4">
      <nav className="flex items-center gap-1.5 text-sm text-ink-2" aria-label="breadcrumb">
        <Link to="/" className="hover:text-ink hover:underline">{s.nav.feed}</Link>
        <ChevronRight className="h-3.5 w-3.5" aria-hidden />
        <span className="text-ink">{s.post.title}</span>
      </nav>
      <div>
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-bold tracking-tight">{s.post.title}</h1>
          {v.case ? (
            <Link to={`/cases/${v.case.id}`} className="text-sm font-medium text-brand-700 hover:underline">{s.card.title(v.case.id)} →</Link>
          ) : (
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-ink-2">{s.post.notChecked}</span>
          )}
        </div>
        <p className="mt-1 text-sm text-ink-2">
          {[p.source === "telegram" ? "Telegram" : p.source, p.channel ? `@${p.channel}` : null, p.date ? fmtDate(p.date) : null,
            p.views ? s.common.views(p.views) : null].filter(Boolean).join(" · ")}
        </p>
      </div>

      <DupBanner v={v} />

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="space-y-4">
          <Card
            title={s.card.post}
            right={p.url && (
              <a href={p.url} target="_blank" rel="noreferrer noopener" className="text-sm text-brand-800 hover:underline">
                {s.common.openOriginal} ↗
              </a>
            )}
          >
            <p className="mb-3 text-xs text-ink-2">
              {[p.channel ? `@${p.channel}` : p.source, p.date ? fmtDate(p.date) : null, p.views ? s.common.views(p.views) : null]
                .filter(Boolean)
                .join(" · ")}
            </p>
            <HighlightedText text={p.text} result={v.prelim} />
          </Card>

          {media.map((m) => (
            <Card key={m.src} title={s.card.media[m.kind]}>
              {m.kind === "video" && <p className="mb-2 text-xs text-ink-2">{s.post.videoHint}</p>}
              <MediaView src={m.src} kind={m.kind} hidden hiddenText={s.post.unchecked} lazy={m.kind === "video"} />
            </Card>
          ))}

          <Card title={s.post.prelim}>
            <p className="mb-3 text-sm text-ink-2">{s.post.prelimHint}</p>
            {prelimShown.length > 0 ? <ViolationList violations={prelimShown} /> : <p className="text-sm">{s.post.prelimClean}</p>}
          </Card>
        </div>

        <div className="space-y-4">
          {!v.case && (
            <Card>
              <button type="button" disabled={open.isPending} onClick={() => open.mutate()}
                className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-brand-500 px-4 py-3 font-semibold text-white hover:bg-brand-600 disabled:opacity-50">
                <Sparkles className="h-4 w-4" aria-hidden />
                {open.isPending ? s.feed.checking : s.feed.checkAi}
              </button>
              {limitHit && <p className="mt-2 text-sm">▲ {s.feed.limit}</p>}
              {open.error && !limitHit && <div className="mt-2"><ErrorBox error={open.error} /></div>}
            </Card>
          )}

          {v.entities.length > 0 && (
            <Card title={s.post.contacts}>
              <ul className="space-y-1.5 text-sm">
                {v.entities.map((e) => (
                  <li key={`${e.kind}:${e.value}`} className="break-all">
                    {e.raw || e.value}
                    {e.elsewhere > 0 && (
                      <Link to="/links" className="text-crit hover:underline"> · {s.post.elsewhere(e.elsewhere)}</Link>
                    )}
                  </li>
                ))}
              </ul>
            </Card>
          )}

          {v.copy_posts.length > 0 && (
            <Card title={`${s.post.copiesTitle} (${v.copy_posts.length})`}>
              <ul className="space-y-1.5 text-sm">
                {v.copy_posts.map((c) => (
                  <li key={c.post_id} className="flex flex-wrap items-center gap-2">
                    <Link to={c.case_id ? `/cases/${c.case_id}` : `/posts/${encodeURIComponent(c.post_id)}`} className="hover:underline">
                      {c.channel ? `@${c.channel}` : c.post_id}
                    </Link>
                    <span className="text-xs text-ink-2">{c.date ? fmtDate(c.date) : ""}</span>
                    {c.case_id && <span className="text-xs">{s.card.title(c.case_id)}</span>}
                    {c.state && <StateBadge state={c.state} />}
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
