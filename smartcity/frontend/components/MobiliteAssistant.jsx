// Assistant de mobilité (IA) : le citoyen écrit ou dit sa demande ; l'assistant conseille un trajet,
// montre les stations autour de lui sur la carte et pré-remplit la réservation (le citoyen confirme lui-même).
import { useEffect, useRef, useState } from "react";
import { usePage } from "@inertiajs/react";
import { ArrowUp, Bike, BookOpen, CalendarCheck, Loader2, LocateFixed, Mic, Sparkles, Square, Trash2, Volume2, VolumeX, X } from "lucide-react";
import { STATION_ICONS, cn } from "../lib/ui";

const SUGGESTIONS = [
  "Quels véhicules sont disponibles autour de moi ?",
  "Je veux aller de La Marsa à Carthage demain à 8h",
  "Il pleut, quel véhicule me conseilles-tu ?",
  "Je suis en retard, mon QR marche encore ?",
];
const MAX_SECONDES = 90;

// L'IA met parfois des mots en gras avec **…** : on les affiche en gras plutôt qu'avec les astérisques.
const Rich = ({ text }) => text.split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <b key={i}>{part}</b> : part));
// Texte lu à voix haute : sans gras, sans sources entre crochets, sans emoji.
const forSpeech = (t) => t.replace(/\*\*/g, "").replace(/\[[^\]]*\]/g, "").replace(/[\u{1F300}-\u{1FAFF}☀-➿]/gu, "").replace(/CO₂/g, "CO2");

const fmtDate = (s) => new Date(s).toLocaleString("fr-FR", { weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });
const fmtSec = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

function Proposal({ p, onApply, applied }) {
  const Icon = STATION_ICONS[p.type] || Bike;
  return (
    <div className="mt-2 rounded-2xl border border-green/30 bg-mint/60 p-3 text-sm text-ink">
      <p className="flex items-center gap-2 font-semibold text-green">
        <Icon className="size-4" /> {p.nombre} × {p.type_label}
      </p>
      <p className="mt-1">
        {p.depart_nom} → {p.arrivee_nom}
      </p>
      <p className="text-xs text-muted first-letter:uppercase">{fmtDate(p.date_depart)}</p>
      <button
        type="button"
        onClick={() => onApply(p)}
        className="mt-2.5 flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-deep px-3 py-2 text-[13px] font-semibold text-paper transition hover:bg-green"
      >
        <CalendarCheck className="size-4" /> {applied ? "Formulaire rempli ✓" : "Pré-remplir ma réservation"}
      </button>
    </div>
  );
}

/** Enregistrement vocal : micro, niveau sonore en direct (pour voir qu'on est entendu), durée. */
function useRecorder(onAudio, onError) {
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [levels, setLevels] = useState(() => Array(24).fill(0.08));
  const r = useRef({});

  function cleanup() {
    const c = r.current;
    clearInterval(c.timer);
    cancelAnimationFrame(c.raf);
    c.stream?.getTracks().forEach((t) => t.stop());
    c.ctx?.close().catch(() => {});
    r.current = {};
    setRecording(false);
    setSeconds(0);
    setLevels(Array(24).fill(0.08));
  }

  async function start() {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) return onError("Votre navigateur ne permet pas l'enregistrement vocal.");
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch {
      return onError(window.isSecureContext ? "Micro refusé : autorisez-le dans votre navigateur (icône à gauche de l'adresse)." : "Le micro ne fonctionne qu'en https ou sur localhost.");
    }
    const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"].find((m) => MediaRecorder.isTypeSupported(m)) || "";
    const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
    const chunks = [];
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    rec.onstop = () => {
      const send = !r.current.cancelled;
      const type = rec.mimeType || "audio/webm";
      cleanup();
      if (send && chunks.length) onAudio(new Blob(chunks, { type }));
    };
    // Niveau sonore en direct.
    const ctx = new AudioContext();
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 64;
    ctx.createMediaStreamSource(stream).connect(analyser);
    const data = new Uint8Array(analyser.frequencyBinCount);
    const tick = () => {
      analyser.getByteFrequencyData(data);
      setLevels(Array.from({ length: 24 }, (_, i) => Math.max(0.08, data[i % data.length] / 255)));
      r.current.raf = requestAnimationFrame(tick);
    };
    r.current = { rec, stream, ctx, raf: requestAnimationFrame(tick), started: Date.now() };
    r.current.timer = setInterval(() => {
      const s = Math.floor((Date.now() - r.current.started) / 1000);
      setSeconds(s);
      if (s >= MAX_SECONDES) stop();
    }, 250);
    rec.start();
    setRecording(true);
  }

  function stop(cancel = false) {
    const c = r.current;
    if (!c.rec) return;
    c.cancelled = cancel;
    c.rec.state !== "inactive" ? c.rec.stop() : cleanup();
  }

  useEffect(() => () => stop(true), []);
  return { recording, seconds, levels, start, stop };
}

export default function MobiliteAssistant({ onApply, position, onLocate, locating, onMap }) {
  const { urls, csrf_token } = usePage().props;
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([]); // {role, content, proposition?, sources?, error?}
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [speak, setSpeak] = useState(false);
  const [applied, setApplied] = useState(null);
  const end = useRef(null);
  const voice = useRecorder(transcribe, (msg) => setMessages((m) => [...m, { role: "assistant", content: msg, error: true }]));

  // Accolades obligatoires : un effet ne doit rien renvoyer (scrollIntoView renvoie une promesse dans les navigateurs récents).
  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy, open, transcribing]);

  useEffect(() => {
    if (!speak) window.speechSynthesis?.cancel();
  }, [speak]);

  function say(t) {
    if (!speak || !window.speechSynthesis) return;
    const u = new SpeechSynthesisUtterance(forSpeech(t));
    u.lang = "fr-FR";
    u.voice = window.speechSynthesis.getVoices().find((v) => v.lang.startsWith("fr")) || null;
    u.rate = 1.05;
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(u);
  }

  const post = (url, body, headers = {}) =>
    fetch(url, { method: "POST", credentials: "same-origin", headers: { "X-CSRFToken": csrf_token, Accept: "application/json", ...headers }, body }).then(async (res) => {
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.erreur || "L'assistant n'a pas pu répondre.");
      return data;
    });

  async function send(content) {
    content = content.trim();
    if (!content || busy) return;
    const history = [...messages, { role: "user", content }];
    setMessages(history);
    setText("");
    setBusy(true);
    try {
      const payload = { messages: history.filter((m) => !m.error).map(({ role, content }) => ({ role, content })), position };
      const data = await post(urls.mobilite_assistant, JSON.stringify(payload), { "Content-Type": "application/json" });
      setMessages((m) => [...m, { role: "assistant", content: data.reponse, proposition: data.proposition, sources: data.sources }]);
      if (data.carte) onMap?.(data.carte);
      say(data.reponse);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", content: e.message || "Connexion impossible.", error: true }]);
    } finally {
      setBusy(false);
    }
  }

  async function transcribe(blob) {
    setTranscribing(true);
    const body = new FormData();
    body.append("audio", blob, `message.${blob.type.includes("mp4") ? "mp4" : blob.type.includes("ogg") ? "ogg" : "webm"}`);
    try {
      const data = await post(urls.mobilite_assistant_voix, body);
      send(data.texte); // comme une note vocale : le texte part directement
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", content: e.message, error: true }]);
    } finally {
      setTranscribing(false);
    }
  }

  // La fenêtre se réduit pour laisser voir le formulaire rempli ; la conversation est gardée.
  function apply(p) {
    setApplied(p);
    setOpen(false);
    onApply(p);
  }

  if (!open)
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="group fixed right-5 bottom-5 z-[1100] flex cursor-pointer items-center gap-2.5 rounded-full bg-deep py-3.5 pr-5 pl-4 text-sm font-semibold text-paper shadow-[0_18px_45px_#15362e55] transition hover:-translate-y-0.5 hover:bg-green"
      >
        <span className="relative grid size-7 place-items-center rounded-full bg-lime/20">
          <Sparkles className="size-4 text-lime" />
          <i className="absolute inset-0 animate-ping rounded-full bg-lime/25" />
        </span>
        Assistant mobilité
      </button>
    );

  const working = busy || transcribing;
  return (
    <section
      aria-label="Assistant de mobilité"
      className="fixed right-5 bottom-5 z-[1100] flex h-[min(40rem,calc(100vh-6rem))] w-[min(26rem,calc(100vw-2.5rem))] flex-col overflow-hidden rounded-[1.75rem] border border-line bg-paper shadow-[0_24px_70px_#15362e40]"
    >
      <header className="flex items-center gap-2 bg-deep px-4 py-3.5 text-paper">
        <span className="grid size-9 shrink-0 place-items-center rounded-full bg-lime/20">
          <Sparkles className="size-4 text-lime" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="font-semibold">Assistant mobilité</p>
          <p className="truncate text-xs text-paper/60">{position ? "📍 Position partagée" : "Trajets, conseils et règles du service"}</p>
        </div>
        <button
          type="button"
          onClick={onLocate}
          title={position ? "Position partagée (actualiser)" : "Partager ma position"}
          className={cn("grid size-9 cursor-pointer place-items-center rounded-full transition", position ? "bg-[#2f7fe0] text-white" : "hover:bg-white/10")}
        >
          {locating ? <Loader2 className="size-4 animate-spin" /> : <LocateFixed className="size-4" />}
        </button>
        <button
          type="button"
          onClick={() => setSpeak((v) => !v)}
          title={speak ? "Ne plus lire les réponses" : "Lire les réponses à voix haute"}
          aria-pressed={speak}
          className={cn("grid size-9 cursor-pointer place-items-center rounded-full transition", speak ? "bg-lime text-deep" : "hover:bg-white/10")}
        >
          {speak ? <Volume2 className="size-4" /> : <VolumeX className="size-4" />}
        </button>
        <button type="button" onClick={() => (setOpen(false), setSpeak(false))} aria-label="Fermer" className="grid size-9 cursor-pointer place-items-center rounded-full hover:bg-white/10">
          <X className="size-4" />
        </button>
      </header>

      <div className="flex-1 space-y-3 overflow-y-auto px-4 py-4">
        {messages.length === 0 && (
          <div>
            <p className="text-sm text-muted">Écrivez ou dites-moi où vous voulez aller : je vous conseille le véhicule le plus adapté, je vous montre les stations autour de vous et je prépare votre réservation.</p>
            <div className="mt-3 flex flex-col gap-2">
              {SUGGESTIONS.map((s) => (
                <button key={s} type="button" onClick={() => send(s)} className="cursor-pointer rounded-2xl border border-line px-3.5 py-2.5 text-left text-[13px] transition hover:border-green hover:bg-mint/40 hover:text-green">
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) =>
          m.role === "user" ? (
            <p key={i} className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-deep px-3.5 py-2.5 text-sm whitespace-pre-line text-paper">
              {m.content}
            </p>
          ) : (
            <div key={i} className="max-w-[92%]">
              <p className={cn("rounded-2xl rounded-bl-md px-3.5 py-2.5 text-sm whitespace-pre-line", m.error ? "bg-coral/15 text-[#9b3b1c]" : "bg-ink/[0.05] text-ink")}>
                <Rich text={m.content} />
              </p>
              {m.proposition && <Proposal p={m.proposition} onApply={apply} applied={applied === m.proposition} />}
              {m.sources?.length > 0 && (
                <p className="mt-1.5 flex flex-wrap items-center gap-1 text-[11px] text-muted">
                  <BookOpen className="size-3" />
                  {[...new Set(m.sources.map((s) => s.source))].map((s) => (
                    <span key={s} className="rounded-full bg-ink/5 px-2 py-0.5">
                      {s}
                    </span>
                  ))}
                </p>
              )}
            </div>
          ),
        )}
        {working && (
          <p className="flex w-fit items-center gap-2 rounded-2xl bg-ink/[0.05] px-3.5 py-2.5 text-sm text-muted">
            <Loader2 className="size-3.5 animate-spin" /> {transcribing ? "Je transcris votre message vocal…" : "L'assistant réfléchit…"}
          </p>
        )}
        <div ref={end} />
      </div>

      {voice.recording ? (
        <div className="flex items-center gap-3 border-t border-line p-3">
          <button type="button" onClick={() => voice.stop(true)} aria-label="Annuler l'enregistrement" title="Annuler" className="grid size-10 shrink-0 cursor-pointer place-items-center rounded-full text-muted hover:bg-ink/5 hover:text-coral">
            <Trash2 className="size-4" />
          </button>
          <div className="flex h-10 flex-1 items-center gap-2 rounded-2xl bg-coral/10 px-3">
            <i className="size-2.5 shrink-0 animate-pulse rounded-full bg-coral" />
            <span className="w-10 text-[13px] font-semibold text-[#b4532f] tabular-nums">{fmtSec(voice.seconds)}</span>
            <div aria-hidden="true" className="flex h-6 flex-1 items-center justify-end gap-[3px]">
              {voice.levels.map((l, i) => (
                <span key={i} className="w-[3px] rounded-full bg-coral transition-[height] duration-75" style={{ height: `${Math.round(l * 100)}%` }} />
              ))}
            </div>
          </div>
          <button type="button" onClick={() => voice.stop()} aria-label="Envoyer le message vocal" title="Envoyer" className="grid size-10 shrink-0 cursor-pointer place-items-center rounded-full bg-coral text-white transition hover:bg-[#c94f2c]">
            <Square className="size-3.5 fill-current" />
          </button>
        </div>
      ) : (
        <form onSubmit={(e) => (e.preventDefault(), send(text))} className="flex items-end gap-2 border-t border-line p-3">
          <textarea
            rows={1}
            value={text}
            maxLength={1000}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && (e.preventDefault(), send(text))}
            placeholder="Où voulez-vous aller ?"
            className="max-h-28 flex-1 resize-none rounded-2xl border border-line px-3.5 py-2.5 text-sm outline-none focus:border-green"
          />
          {text.trim() ? (
            <button type="submit" disabled={working} aria-label="Envoyer" className="grid size-10 shrink-0 cursor-pointer place-items-center rounded-full bg-deep text-paper transition hover:bg-green disabled:opacity-40">
              <ArrowUp className="size-4" />
            </button>
          ) : (
            <button type="button" onClick={voice.start} disabled={working} aria-label="Parler" title="Message vocal" className="grid size-10 shrink-0 cursor-pointer place-items-center rounded-full bg-deep text-paper transition hover:bg-green disabled:opacity-40">
              <Mic className="size-4" />
            </button>
          )}
        </form>
      )}
    </section>
  );
}
