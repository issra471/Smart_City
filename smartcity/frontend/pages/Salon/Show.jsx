// Salon d'un quartier : discussion entre voisins, signalements partagés (avec réponses), messages de la Mairie.
import { isValidElement, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Head, Link, usePage } from "@inertiajs/react";
import { ArrowLeft, Check, CheckCircle2, Clock3, CornerDownRight, ExternalLink, Flag, Landmark, LoaderCircle, Lock, MessagesSquare, Plus, Reply, Send, ShieldAlert, ThumbsUp, Trash2, Trophy, Users, Vote, Wrench, X } from "lucide-react";
import { adminLayout, appLayout } from "../../layouts/AppShell";
import { Badge, REPORT_ICONS, STATUS_TONE, cn, fmtRelative, fmtTime } from "../../lib/ui";

const POLL_MS = 3000;

function dayLabel(iso) {
  const d = new Date(iso);
  const today = new Date();
  const yesterday = new Date(Date.now() - 864e5);
  if (d.toDateString() === today.toDateString()) return "Aujourd'hui";
  if (d.toDateString() === yesterday.toDateString()) return "Hier";
  return d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
}

function post(url, csrf, data = {}) {
  const body = new FormData();
  Object.entries(data).forEach(([k, v]) => v != null && body.append(k, v));
  return fetch(url, { method: "POST", body, headers: { "X-CSRFToken": csrf }, credentials: "same-origin" }).then(async (r) => ({ ok: r.ok, data: await r.json().catch(() => ({})) }));
}

function Quote({ q, mine }) {
  return (
    <div className={cn("mb-1.5 rounded-lg border-l-[3px] px-2.5 py-1 text-xs", mine ? "border-lime bg-white/15 text-paper/85" : "border-green bg-mint/60 text-ink/75")}>
      <b className="block">{q.is_report ? "📍 Signalement" : q.is_poll ? "📊 Sondage" : q.author}</b>
      <span className="line-clamp-2">{q.text}</span>
    </div>
  );
}

function Actions({ m, onReply, onDelete, onReport }) {
  return (
    <div className="flex items-center gap-0.5 opacity-0 transition group-hover:opacity-100 focus-within:opacity-100">
      <button type="button" title="Répondre" aria-label="Répondre" onClick={() => onReply(m)} className="grid size-7 cursor-pointer place-items-center rounded-full text-muted hover:bg-pale hover:text-ink">
        <Reply className="size-3.5" />
      </button>
      {m.can_report && (
        <button type="button" title={m.reported_by_me ? "Déjà signalé" : "Signaler un message déplacé"} aria-label="Signaler" disabled={m.reported_by_me} onClick={() => onReport(m)} className="grid size-7 cursor-pointer place-items-center rounded-full text-muted hover:bg-coral/10 hover:text-[#b4532f] disabled:opacity-40">
          <Flag className="size-3.5" />
        </button>
      )}
      {m.can_delete && (
        <button type="button" title="Supprimer" aria-label="Supprimer" onClick={() => onDelete(m)} className="grid size-7 cursor-pointer place-items-center rounded-full text-muted hover:bg-coral/10 hover:text-[#b4532f]">
          <Trash2 className="size-3.5" />
        </button>
      )}
    </div>
  );
}

function TextMessage({ m, flash, ...handlers }) {
  const mine = m.mine;
  return (
    <div id={`m-${m.id}`} className={cn("group flex items-end gap-2", mine ? "flex-row-reverse" : "")}>
      <div className={cn("max-w-[min(32rem,82%)] rounded-[1.25rem] px-3.5 py-2.5 transition-shadow", mine ? "rounded-br-md bg-green text-paper" : m.official ? "rounded-bl-md bg-deep text-paper" : "rounded-bl-md border border-line bg-paper", flash && "ring-4 ring-lime")}>
        {!mine && (
          <p className={cn("mb-0.5 flex items-center gap-1.5 text-xs font-bold", m.official ? "text-lime" : "text-green")}>
            {m.official && <Landmark className="size-3.5" />}
            {m.author}
            {m.official && <span className="rounded-full bg-lime/20 px-1.5 text-[10px] tracking-wide uppercase">officiel</span>}
          </p>
        )}
        {m.reply_to && <Quote q={m.reply_to} mine={mine || m.official} />}
        {m.deleted ? <p className="text-sm italic opacity-60">Message supprimé</p> : <p className="text-[15px] leading-snug break-words whitespace-pre-line">{m.text}</p>}
        <p className={cn("mt-1 flex items-center justify-end gap-2 text-[10px]", mine || m.official ? "text-paper/60" : "text-muted")}>
          {m.reports > 0 && (
            <span className="flex items-center gap-0.5 rounded-full bg-coral px-1.5 text-paper">
              <ShieldAlert className="size-3" /> signalé {m.reports}×
            </span>
          )}
          {fmtTime(m.date)}
        </p>
      </div>
      {!m.deleted && <Actions m={m} {...handlers} />}
    </div>
  );
}

function ReportCard({ m, flash, onReply, onSupport }) {
  const r = m.report;
  const Icon = REPORT_ICONS[r.category] || MessagesSquare;
  return (
    <div id={`m-${m.id}`} className={cn("mx-auto w-full max-w-md overflow-hidden rounded-[1.25rem] border-2 border-deep/80 bg-paper shadow-sm transition-shadow", flash && "ring-4 ring-lime")}>
      <p className="flex items-center justify-between gap-2 bg-deep px-3.5 py-2 text-[11px] font-semibold tracking-wide text-lime uppercase">
        <span>📍 Signalement partagé par {m.author}</span>
        <span className="font-normal text-paper/60 normal-case">{fmtTime(m.date)}</span>
      </p>
      <div className="flex items-start gap-3 p-3.5">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-mint text-green">
          <Icon className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="font-serif text-lg leading-tight">{r.title}</p>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted">
            <Badge tone={STATUS_TONE[r.status]} dot>
              {r.status_label}
            </Badge>
            {r.category_label}
            {r.address && ` · ${r.address}`}
          </p>
        </div>
      </div>
      <div className="flex flex-wrap gap-2 border-t border-line px-3.5 py-2.5">
        <Link href={r.url} className="flex items-center gap-1.5 rounded-full border border-line px-3 py-1.5 text-xs font-semibold hover:border-ink/30">
          <ExternalLink className="size-3.5" /> Voir
        </Link>
        {r.can_support && (
          <button
            type="button"
            onClick={() => onSupport(r)}
            className={cn("flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold transition", r.supported ? "border-green bg-green text-paper" : "border-line hover:border-ink/30")}
          >
            <ThumbsUp className="size-3.5" /> Moi aussi · {r.supports}
          </button>
        )}
        {!r.can_support && r.supports > 0 && <span className="flex items-center gap-1.5 px-1 text-xs text-muted"><ThumbsUp className="size-3.5" /> {r.supports}</span>}
        <button type="button" onClick={() => onReply(m)} className="ml-auto flex cursor-pointer items-center gap-1.5 rounded-full bg-mint px-3 py-1.5 text-xs font-semibold text-green hover:bg-mint/70">
          <Reply className="size-3.5" /> Répondre
        </button>
      </div>
    </div>
  );
}

/** Sondage : on vote d'un toucher ; les barres apparaissent après le vote et bougent en direct. */
function PollCard({ m, flash, onReply, onVote, onClose, onDeletePoll }) {
  const p = m.poll;
  const [busy, setBusy] = useState(null);
  if (m.deleted || p.deleted)
    return (
      <p id={`m-${m.id}`} className="self-center rounded-full bg-paper px-4 py-1.5 text-xs text-muted italic">
        Sondage supprimé
      </p>
    );
  const act = async (key, fn) => (setBusy(key), await fn(), setBusy(null));

  return (
    <div id={`m-${m.id}`} className={cn("mx-auto w-full max-w-md overflow-hidden rounded-[1.25rem] border-2 border-green/70 bg-paper shadow-sm transition-shadow", flash && "ring-4 ring-lime")}>
      <p className="flex items-center justify-between gap-2 bg-green px-3.5 py-2 text-[11px] font-semibold tracking-wide text-paper uppercase">
        <span className="flex items-center gap-1.5">
          <Vote className="size-3.5" /> Sondage · {p.official ? "🏛️ Mairie" : p.author}
        </span>
        <span className="flex items-center gap-1 font-normal normal-case">
          {p.open ? (
            <>
              <Clock3 className="size-3" /> fin {fmtRelative(p.ends)}
            </>
          ) : (
            <>
              <Lock className="size-3" /> terminé
            </>
          )}
        </span>
      </p>
      <div className="p-3.5">
        <p className="font-serif text-xl leading-tight">{p.question}</p>
        <ul className="mt-3 flex flex-col gap-2">
          {p.options.map((o) => {
            const mine = p.my_choice === o.id;
            const clickable = p.can_vote && !mine;
            return (
              <li key={o.id}>
                <button
                  type="button"
                  disabled={!clickable || busy}
                  onClick={() => act(o.id, () => onVote(p, o))}
                  aria-pressed={mine}
                  className={cn(
                    "relative flex w-full items-center gap-2 overflow-hidden rounded-xl border px-3 py-2.5 text-left text-sm transition",
                    mine ? "border-green" : o.winner ? "border-deep" : "border-line",
                    clickable ? "cursor-pointer hover:border-green" : "cursor-default",
                  )}
                >
                  {p.show_results && (
                    <span aria-hidden="true" className={cn("absolute inset-y-0 left-0 transition-[width] duration-700", o.winner ? "bg-lime/60" : mine ? "bg-mint" : "bg-ink/[0.06]")} style={{ width: `${o.pct}%` }} />
                  )}
                  <span className={cn("relative grid size-5 shrink-0 place-items-center rounded-full border-2", mine ? "border-green bg-green text-paper" : "border-ink/25")}>
                    {busy === o.id ? <LoaderCircle className="size-3 animate-spin" /> : mine && <Check className="size-3" />}
                  </span>
                  <span className={cn("relative flex-1", (mine || o.winner) && "font-semibold")}>
                    {o.text}
                    {o.winner && <Trophy className="ml-1.5 inline size-4 text-[#9a6c0c]" />}
                  </span>
                  {p.show_results && (
                    <span className="relative text-xs font-semibold tabular-nums">
                      {o.pct} % <span className="font-normal text-muted">({o.votes})</span>
                    </span>
                  )}
                </button>
              </li>
            );
          })}
        </ul>
        <p className="mt-2.5 text-xs text-muted">
          {p.total} vote{p.total > 1 ? "s" : ""}
          {p.open && !p.show_results && p.can_vote && " · votez pour voir les résultats"}
          {p.open && p.my_choice && " · touchez un autre choix pour changer d'avis"}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-2 border-t border-line px-3.5 py-2.5">
        <button type="button" onClick={() => onReply(m)} className="flex cursor-pointer items-center gap-1.5 rounded-full bg-mint px-3 py-1.5 text-xs font-semibold text-green hover:bg-mint/70">
          <Reply className="size-3.5" /> Répondre
        </button>
        <span className="ml-auto flex items-center gap-1">
          {p.can_close && (
            <button type="button" disabled={!!busy} onClick={() => act("close", () => onClose(p))} className="flex cursor-pointer items-center gap-1.5 rounded-full border border-line px-3 py-1.5 text-xs font-semibold hover:border-ink/30">
              {busy === "close" ? <LoaderCircle className="size-3.5 animate-spin" /> : <Lock className="size-3.5" />} Fermer
            </button>
          )}
          {p.can_delete && (
            <button type="button" title="Supprimer le sondage" aria-label="Supprimer le sondage" onClick={() => onDeletePoll(p)} className="grid size-8 cursor-pointer place-items-center rounded-full text-muted hover:bg-coral/10 hover:text-[#b4532f]">
              <Trash2 className="size-3.5" />
            </button>
          )}
        </span>
      </div>
    </div>
  );
}

function ResultCard({ m, flash }) {
  if (m.deleted) return null;
  return (
    <div id={`m-${m.id}`} className={cn("mx-auto flex w-full max-w-md items-center gap-3 rounded-[1.25rem] bg-deep px-4 py-3 text-paper", flash && "ring-4 ring-lime")}>
      <span className="grid size-10 shrink-0 place-items-center rounded-full bg-lime text-deep">
        <Trophy className="size-5" />
      </span>
      <div className="min-w-0">
        <p className="text-[11px] font-semibold tracking-wide text-lime uppercase">Résultat du sondage · {fmtTime(m.date)}</p>
        <p className="truncate text-sm text-paper/70">{m.poll?.question}</p>
        <p className="font-semibold">{m.text}</p>
      </div>
    </div>
  );
}

/** Formulaire « Nouveau sondage » : question, 2 à 6 choix, durée. */
function PollComposer({ durations, url, csrf, onDone, onCancel }) {
  const [question, setQuestion] = useState("");
  const [options, setOptions] = useState(["", "", ""]);
  const [duration, setDuration] = useState(durations[0]?.value);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const filled = options.filter((o) => o.trim()).length;

  const publish = async () => {
    setBusy(true);
    setError("");
    const body = new FormData();
    body.append("question", question);
    body.append("duree", duration);
    options.forEach((o) => o.trim() && body.append("choix", o));
    const r = await fetch(url, { method: "POST", body, headers: { "X-CSRFToken": csrf }, credentials: "same-origin" });
    const data = await r.json().catch(() => ({}));
    setBusy(false);
    if (!r.ok) return setError(data.error || "Sondage non publié. Réessayez.");
    onDone(data.message);
  };

  return (
    <div className="mb-3 rounded-2xl border border-green/40 bg-mint/30 p-3">
      <div className="mb-2 flex items-center justify-between">
        <p className="flex items-center gap-2 text-sm font-semibold">
          <Vote className="size-4 text-green" /> Nouveau sondage
        </p>
        <button type="button" aria-label="Fermer" onClick={onCancel} className="cursor-pointer text-muted hover:text-ink">
          <X className="size-4" />
        </button>
      </div>
      <input id="sondage-question" value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={150} placeholder="Votre question, ex. Où installer le nouveau banc ?" className="w-full rounded-xl border border-line bg-paper px-3 py-2 text-sm outline-none focus:border-green" />
      <div className="mt-2 flex flex-col gap-1.5">
        {options.map((o, i) => (
          <div key={i} className="flex items-center gap-1.5">
            <input
              id={`sondage-choix-${i}`}
              value={o}
              maxLength={80}
              onChange={(e) => setOptions((l) => l.map((x, j) => (j === i ? e.target.value : x)))}
              placeholder={`Choix ${i + 1}`}
              className="min-w-0 flex-1 rounded-xl border border-line bg-paper px-3 py-1.5 text-sm outline-none focus:border-green"
            />
            {options.length > 2 && (
              <button type="button" aria-label={`Retirer le choix ${i + 1}`} onClick={() => setOptions((l) => l.filter((_, j) => j !== i))} className="grid size-7 cursor-pointer place-items-center rounded-full text-muted hover:bg-paper">
                <X className="size-3.5" />
              </button>
            )}
          </div>
        ))}
      </div>
      {options.length < 6 && (
        <button type="button" onClick={() => setOptions((l) => [...l, ""])} className="mt-1.5 flex cursor-pointer items-center gap-1 text-xs font-semibold text-green hover:underline">
          <Plus className="size-3.5" /> Ajouter un choix
        </button>
      )}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-1">
          {durations.map((d) => (
            <button
              key={d.value}
              type="button"
              aria-pressed={duration === d.value}
              onClick={() => setDuration(d.value)}
              className={cn("cursor-pointer rounded-full border px-3 py-1 text-xs font-semibold", duration === d.value ? "border-deep bg-deep text-lime" : "border-line bg-paper")}
            >
              {d.label}
            </button>
          ))}
        </div>
        <button type="button" disabled={busy || question.trim().length < 5 || filled < 2} onClick={publish} className="flex cursor-pointer items-center gap-1.5 rounded-full bg-green px-4 py-2 text-sm font-semibold text-paper hover:bg-dark disabled:cursor-not-allowed disabled:opacity-40">
          {busy && <LoaderCircle className="size-4 animate-spin" />} Publier le sondage
        </button>
      </div>
      {error && <p className="mt-2 text-xs font-medium text-[#b4532f]">{error}</p>}
    </div>
  );
}

function StatusCard({ m }) {
  const done = m.report?.status === "resolu" || m.text === "Réparé";
  const Icon = done ? CheckCircle2 : Wrench;
  return (
    <div id={`m-${m.id}`} className="flex justify-center">
      <Link href={m.report?.url || "#"} className={cn("flex items-center gap-2 rounded-full px-4 py-2 text-xs font-semibold", done ? "bg-lime/50 text-deep" : "bg-[#f4c95d]/30 text-[#7a5a10]")}>
        <Icon className="size-4" /> {m.text} : {m.report?.title} · {fmtTime(m.date)}
      </Link>
    </div>
  );
}

export default function SalonShow({ district, messages: initial, highlight, max_length, official, poll_durations, urls }) {
  const { csrf_token } = usePage().props;
  const [msgs, setMsgs] = useState(initial);
  const [text, setText] = useState("");
  const [reply, setReply] = useState(null);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const [flashId, setFlashId] = useState(highlight);
  const [composingPoll, setComposingPoll] = useState(false);
  const list = useRef(null);
  const input = useRef(null);
  const lastId = useRef(initial.at(-1)?.id || 0);
  const firstId = useRef(initial[0]?.id || 0);
  const stick = useRef(true); // rester collé en bas quand on y est déjà

  const toBottom = () => list.current && (list.current.scrollTop = list.current.scrollHeight);
  // Un sondage peut apparaître deux fois (carte du sondage + carte du résultat) : on met à jour les deux.
  const updatePolls = useCallback((polls) => {
    const byId = new Map(polls.map((p) => [p.id, p]));
    setMsgs((all) => all.map((m) => (m.poll && byId.has(m.poll.id) ? { ...m, poll: byId.get(m.poll.id) } : m)));
  }, []);
  const merge = useCallback((incoming) => {
    if (!incoming.length) return;
    setMsgs((all) => {
      const ids = new Set(all.map((m) => m.id));
      const fresh = incoming.filter((m) => !ids.has(m.id));
      return fresh.length ? [...all, ...fresh] : all;
    });
    lastId.current = Math.max(lastId.current, ...incoming.map((m) => m.id));
  }, []);

  // Position de départ : sur le message demandé (signalement partagé), sinon tout en bas.
  useLayoutEffect(() => {
    const target = highlight && document.getElementById(`m-${highlight}`);
    if (target) {
      target.scrollIntoView({ block: "center" });
      stick.current = false;
      const t = setTimeout(() => setFlashId(null), 2500);
      return () => clearTimeout(t);
    }
    toBottom();
  }, []);

  useLayoutEffect(() => {
    if (stick.current) toBottom();
  }, [msgs]);

  useEffect(() => {
    let alive = true;
    const tick = () =>
      fetch(`${urls.poll}?apres=${lastId.current}&depuis=${firstId.current}`, { credentials: "same-origin", headers: { Accept: "application/json" } })
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => {
          if (!alive || !d) return;
          merge(d.messages);
          if (d.deleted?.length) setMsgs((all) => all.map((m) => (d.deleted.includes(m.id) && !m.deleted ? { ...m, deleted: true, text: "", can_delete: false, can_report: false } : m)));
          if (d.polls?.length) updatePolls(d.polls);
        })
        .catch(() => {});
    const t = setInterval(tick, POLL_MS);
    return () => ((alive = false), clearInterval(t));
  }, [urls.poll, merge, updatePolls]);

  const onScroll = () => {
    const el = list.current;
    stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 140;
  };

  const send = async (e) => {
    e?.preventDefault();
    const value = text.trim();
    if (!value || sending) return;
    setSending(true);
    setError("");
    const { ok, data } = await post(urls.send, csrf_token, { texte: value, reponse_a: reply?.id });
    setSending(false);
    if (!ok) return setError(data.error || "Message non envoyé. Réessayez.");
    stick.current = true;
    merge([data.message]);
    setText("");
    setReply(null);
    input.current?.focus();
  };

  const startReply = (m) => (setReply(m), input.current?.focus());
  const remove = async (m) => {
    const { ok } = await post(m.delete_url, csrf_token);
    if (ok) setMsgs((all) => all.map((x) => (x.id === m.id ? { ...x, deleted: true, text: "", can_delete: false, can_report: false } : x)));
  };
  const report = async (m) => {
    const { ok } = await post(m.report_url, csrf_token);
    if (ok) setMsgs((all) => all.map((x) => (x.id === m.id ? { ...x, reported_by_me: true } : x)));
  };
  const vote = async (p, o) => {
    const { ok, data } = await post(p.vote_url, csrf_token, { choix: o.id });
    if (ok) updatePolls([data.poll]);
    else setError(data.error || "Vote non enregistré.");
  };
  const closePoll = async (p) => {
    const { ok, data } = await post(p.close_url, csrf_token);
    if (ok) updatePolls([data.poll]);
  };
  const deletePoll = async (p) => {
    const { ok } = await post(p.delete_url, csrf_token);
    if (ok) setMsgs((all) => all.map((m) => (m.poll?.id === p.id ? { ...m, deleted: true, poll: { ...m.poll, deleted: true } } : m)));
  };
  const support = async (r) => {
    const { ok, data } = await post(r.support_url, csrf_token);
    if (ok) setMsgs((all) => all.map((x) => (x.report?.id === r.id ? { ...x, report: { ...x.report, supports: data.supports, supported: data.supported } } : x)));
  };

  let lastDay = null;

  return (
    <>
      <Head title={`Salon · ${district.name}`} />
      <div className="flex h-[calc(100dvh-8.5rem)] flex-col overflow-hidden rounded-[1.75rem] border border-line bg-pale/60 lg:h-[calc(100dvh-5rem)]">
        <header className="flex items-center gap-3 border-b border-line bg-paper px-4 py-3">
          <Link href={urls.list} aria-label="Mes salons" className="grid size-9 place-items-center rounded-full text-muted hover:bg-pale hover:text-ink">
            <ArrowLeft className="size-4" />
          </Link>
          <span className="grid size-11 place-items-center rounded-2xl bg-deep text-lime">
            <MessagesSquare className="size-5" />
          </span>
          <div className="min-w-0 flex-1">
            <h1 className="truncate font-serif text-2xl leading-tight">{district.name}</h1>
            <p className="flex items-center gap-1 text-xs text-muted">
              <Users className="size-3.5" /> {district.members} voisin{district.members > 1 ? "s" : ""} · {official ? "vous écrivez en tant que Mairie" : "salon du quartier"}
            </p>
          </div>
        </header>

        <div ref={list} onScroll={onScroll} className="flex-1 overflow-y-auto px-3 py-4 sm:px-6">
          {msgs.length === 0 ? (
            <div className="grid h-full place-items-center text-center text-sm text-muted">
              <div>
                <MessagesSquare className="mx-auto mb-2 size-8 opacity-40" />
                Aucun message pour l'instant.
                <br />
                Dites bonjour à vos voisins, ou partagez un signalement depuis sa page.
              </div>
            </div>
          ) : (
            <div className="flex flex-col gap-2.5">
              {msgs.map((m) => {
                const day = dayLabel(m.date);
                const sep = day !== lastDay;
                lastDay = day;
                const props = { m, flash: flashId === m.id, onReply: startReply, onDelete: remove, onReport: report };
                return (
                  <div key={m.id} className="flex flex-col gap-2.5">
                    {sep && (
                      <p className="my-2 self-center rounded-full bg-paper px-3 py-1 text-[11px] font-semibold text-muted capitalize shadow-sm">{day}</p>
                    )}
                    {m.type === "sondage" && m.poll ? (
                      <PollCard {...props} onVote={vote} onClose={closePoll} onDeletePoll={deletePoll} />
                    ) : m.type === "resultat" ? (
                      <ResultCard m={m} flash={flashId === m.id} />
                    ) : m.type === "signalement" && m.report ? (
                      <ReportCard {...props} onSupport={support} />
                    ) : m.type === "statut" ? (
                      <StatusCard m={m} />
                    ) : (
                      <TextMessage {...props} />
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <form onSubmit={send} className="border-t border-line bg-paper p-3">
          {composingPoll && (
            <PollComposer
              durations={poll_durations}
              url={urls.create_poll}
              csrf={csrf_token}
              onCancel={() => setComposingPoll(false)}
              onDone={(m) => ((stick.current = true), merge([m]), setComposingPoll(false))}
            />
          )}
          {reply && (
            <div className="mb-2 flex items-start gap-2 rounded-xl bg-mint/60 px-3 py-2 text-xs">
              <CornerDownRight className="mt-0.5 size-3.5 shrink-0 text-green" />
              <div className="min-w-0 flex-1">
                <b>Réponse à {reply.type === "signalement" ? "📍 " + reply.report.title : reply.type === "sondage" ? "📊 " + reply.poll.question : reply.author}</b>
                {reply.type === "texte" && <p className="truncate text-muted">{reply.text}</p>}
              </div>
              <button type="button" aria-label="Annuler la réponse" onClick={() => setReply(null)} className="cursor-pointer text-muted hover:text-ink">
                <X className="size-4" />
              </button>
            </div>
          )}
          {error && <p className="mb-2 rounded-xl bg-coral/10 px-3 py-1.5 text-xs font-medium text-[#b4532f]">{error}</p>}
          <div className="flex items-end gap-2">
            <button
              type="button"
              title="Créer un sondage"
              aria-label="Créer un sondage"
              aria-pressed={composingPoll}
              onClick={() => setComposingPoll((v) => !v)}
              className={cn("grid size-11 shrink-0 cursor-pointer place-items-center rounded-full border transition", composingPoll ? "border-green bg-mint text-green" : "border-line text-muted hover:border-green hover:text-green")}
            >
              <Vote className="size-5" />
            </button>
            <textarea
              id="salon-message"
              ref={input}
              rows={1}
              value={text}
              maxLength={max_length}
              onChange={(e) => (setText(e.target.value), setError(""))}
              onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && (e.preventDefault(), send())}
              placeholder={official ? "Message officiel de la Mairie…" : "Écrire à vos voisins…"}
              className="max-h-32 min-h-11 flex-1 resize-none rounded-2xl border border-line bg-pale px-4 py-2.5 text-[15px] outline-none focus:border-green focus:bg-paper focus:ring-4 focus:ring-green/10"
              style={{ height: `${Math.min(8, Math.max(1, text.split("\n").length)) * 1.5 + 1.25}rem` }}
            />
            <button type="submit" aria-label="Envoyer" disabled={!text.trim() || sending} className="grid size-11 shrink-0 cursor-pointer place-items-center rounded-full bg-green text-paper transition hover:bg-dark disabled:cursor-not-allowed disabled:opacity-40">
              {sending ? <LoaderCircle className="size-5 animate-spin" /> : <Send className="size-5" />}
            </button>
          </div>
          {text.length > max_length - 100 && <p className="mt-1 text-right text-[11px] text-muted tabular-nums">{max_length - text.length} caractères restants</p>}
        </form>
      </div>
    </>
  );
}

SalonShow.layout = (page) => {
  const props = isValidElement(page) ? page.props : page;
  return props?.official ? adminLayout(page) : appLayout(page);
};
