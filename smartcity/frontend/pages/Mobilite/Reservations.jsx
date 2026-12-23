import { useEffect, useMemo, useState } from "react";
import { Head, router, usePage } from "@inertiajs/react";
import { AnimatePresence, motion } from "motion/react";
import QRCode from "qrcode";
import { ArrowRight, BatteryLow, Bike, CalendarCheck, Camera, Check, CircleDot, Disc, Flag, Lightbulb, Link2, Loader2, Lock, Pencil, QrCode, RotateCcw, ScanLine, Sparkles, Timer, TriangleAlert, Wrench, X } from "lucide-react";
import { AlertReporter, AlertRow } from "../../components/Alertes";
import StationMap from "../../components/StationMap";
import { appLayout } from "../../layouts/AppShell";
import { alertsOnRoute, routeBetween } from "../../lib/alertes";
import { Badge, Btn, Elapsed, EmptyState, PageHeader, STATION_ICONS, STATUS_TONE, cn, ease, fmtDay, fmtMonth, fmtRelative, fmtTime, fmtWeekday } from "../../lib/ui";

const formatCode = (c) => `${c.slice(0, 4)}-${c.slice(4)}`;

/** Re-rend le composant toutes les `ms` : le QR s'active tout seul quand l'heure arrive. */
function useNow(ms) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), ms);
    return () => clearInterval(t);
  }, [ms]);
  return now;
}

const isActive = (r, now) => now >= new Date(r.opens) && now <= new Date(r.closes);

function QrTicket({ r, onClose }) {
  const now = useNow(5000);
  const active = isActive(r, now);
  const [src, setSrc] = useState(null);

  useEffect(() => {
    QRCode.toDataURL(r.qr_url, { width: 640, margin: 2, errorCorrectionLevel: "M", color: { dark: "#0f2a23", light: "#ffffff" } }).then(setSrc);
  }, [r.qr_url]);

  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose} className="fixed inset-0 z-50 grid place-items-center bg-deep/70 p-4 backdrop-blur-sm">
      <motion.div
        role="dialog"
        aria-label="QR de la réservation"
        initial={{ y: 30, scale: 0.96 }}
        animate={{ y: 0, scale: 1 }}
        exit={{ y: 20, opacity: 0 }}
        transition={{ duration: 0.35, ease }}
        onClick={(e) => e.stopPropagation()}
        className="relative w-full max-w-sm rounded-[2rem] bg-paper p-6 text-center shadow-2xl"
      >
        <button type="button" aria-label="Fermer" onClick={onClose} className="absolute top-4 right-4 grid size-9 cursor-pointer place-items-center rounded-full bg-ink/5 hover:bg-ink/10">
          <X className="size-4" />
        </button>
        <p className="text-xs font-semibold tracking-[0.14em] text-green uppercase">Billet de trajet</p>
        <h2 className="mt-1 flex flex-wrap items-center justify-center gap-x-2 font-serif text-2xl leading-tight">
          {r.from} <ArrowRight className="size-5 text-green" /> {r.to}
        </h2>
        <p className="mt-1 text-sm text-muted capitalize">
          {fmtWeekday(r.date)} · {fmtTime(r.date)} · {r.units} {r.type_label.toLowerCase()}
        </p>

        <div className="relative mx-auto mt-5 aspect-square w-full max-w-[16rem]">
          {src ? <img src={src} alt={`QR ${formatCode(r.code)}`} className={cn("size-full rounded-2xl transition duration-500", !active && "opacity-15 blur-[3px]")} /> : <div className="size-full animate-pulse rounded-2xl bg-pale" />}
          {!active && (
            <div className="absolute inset-0 grid place-items-center">
              <div className="rounded-2xl bg-paper/90 px-4 py-3 shadow-lg">
                <Lock className="mx-auto size-6 text-muted" />
                <p className="mt-1 text-sm font-semibold">{now < new Date(r.opens) ? `S'active à ${fmtTime(r.opens)}` : "Créneau dépassé"}</p>
              </div>
            </div>
          )}
        </div>

        <p className="mt-4 font-mono text-2xl font-semibold tracking-[0.25em]">{formatCode(r.code)}</p>
        <p className={cn("mt-3 flex items-center justify-center gap-2 rounded-2xl px-4 py-3 text-sm font-medium", active ? "bg-lime/50 text-deep" : "bg-ink/5 text-muted")}>
          <ScanLine className="size-4 shrink-0" />
          {active ? `Scannez ce QR à ${r.from} pour déverrouiller` : `Scannez-le à ${r.from} à partir de ${fmtTime(r.opens)}`}
        </p>
      </motion.div>
    </motion.div>
  );
}

const PROBLEM_ICONS = { frein: Disc, pneu: CircleDot, chaine: Link2, batterie: BatteryLow, eclairage: Lightbulb, autre: Wrench };

const GRAVITE = {
  grave: { label: "Panne grave", text: "Véhicule dangereux : il sera réparé en priorité.", cls: "bg-coral text-paper" },
  moyenne: { label: "Panne moyenne", text: "Le véhicule roule mal.", cls: "bg-[#f6c25b] text-deep" },
  legere: { label: "Panne légère", text: "Défaut d'usage, sans danger.", cls: "bg-white/15 text-paper" },
};

/** Photo du problème : l'IA (Gemini) reconnaît les pannes, estime la gravité et rédige la description. */
function PhotoPanne({ r, photo, setPhoto, analyse, setAnalyse, onResult }) {
  const { csrf_token } = usePage().props;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const preview = useMemo(() => (photo ? URL.createObjectURL(photo) : null), [photo]);
  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview]);

  async function choose(e) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setPhoto(file), setAnalyse(null), setError(""), setBusy(true);
    try {
      const body = new FormData();
      body.append("photo", file);
      const res = await fetch(r.photo_url, { method: "POST", body, headers: { "X-CSRFToken": csrf_token || document.cookie.match(/csrftoken=([^;]+)/)?.[1] || "" }, credentials: "same-origin" });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.erreur || "L'analyse de la photo a échoué.");
      setAnalyse(data.analyse), onResult(data.analyse);
    } catch (err) {
      setError(err.message || "L'analyse de la photo a échoué.");
    } finally {
      setBusy(false);
    }
  }

  const g = analyse && GRAVITE[analyse.gravite];
  return (
    <div className="mt-3">
      {!photo ? (
        <label className="flex cursor-pointer items-center gap-3 rounded-2xl border border-dashed border-lime/50 bg-lime/[0.07] px-4 py-3 transition hover:bg-lime/[0.12]">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-lime text-deep">
            <Camera className="size-5" />
          </span>
          <span className="min-w-0">
            <span className="block text-sm font-semibold">Photographier le problème</span>
            <span className="block text-xs text-paper/60">L'IA reconnaît la panne et remplit la déclaration pour vous.</span>
          </span>
          <input type="file" accept="image/*" capture="environment" onChange={choose} className="sr-only" />
        </label>
      ) : (
        <div className="flex gap-3 rounded-2xl bg-white/[0.06] p-2.5">
          <div className="relative size-20 shrink-0 overflow-hidden rounded-xl">
            <img src={preview} alt="Photo du problème" className="size-full object-cover" />
            {busy && (
              <div className="absolute inset-0 grid place-items-center bg-deep/60">
                <Loader2 className="size-5 animate-spin text-lime" />
              </div>
            )}
          </div>
          <div className="min-w-0 flex-1 text-sm">
            {busy && <p className="pt-1 text-paper/75">L'IA examine la photo…</p>}
            {error && <p className="pt-1 text-[#ffb59a]">{error}</p>}
            {analyse && (
              <>
                <p className="flex flex-wrap items-center gap-1.5">
                  <span className="flex items-center gap-1 text-[11px] font-semibold tracking-wide text-lime uppercase">
                    <Sparkles className="size-3" /> Analyse IA
                  </span>
                  {g && <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-bold", g.cls)}>{g.label}</span>}
                </p>
                {analyse.description && <p className="mt-1 leading-snug text-paper/85">{analyse.description}</p>}
                {g && <p className="mt-0.5 text-xs text-paper/55">{g.text}</p>}
              </>
            )}
            <label className="mt-1.5 inline-flex cursor-pointer items-center gap-1 text-xs font-semibold text-paper/60 hover:text-paper">
              <RotateCcw className="size-3" /> Reprendre la photo
              <input type="file" accept="image/*" capture="environment" onChange={choose} className="sr-only" />
            </label>
          </div>
        </div>
      )}
      {analyse?.avertissement && (
        <p className="mt-2 flex items-start gap-1.5 rounded-xl bg-[#f6c25b]/15 px-3 py-2 text-xs text-[#f6d99a]">
          <TriangleAlert className="mt-px size-3.5 shrink-0" /> {analyse.avertissement}
        </p>
      )}
    </div>
  );
}

function FinishForm({ r, onCancel }) {
  const [issues, setIssues] = useState([]);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [photo, setPhoto] = useState(null);
  const [analyse, setAnalyse] = useState(null);
  const toggle = (v) => setIssues((l) => (l.includes(v) ? l.filter((x) => x !== v) : [...l, v]));
  // L'IA pré-remplit ; le citoyen peut tout corriger avant d'envoyer.
  const applyAnalyse = (a) => (setIssues((l) => [...new Set([...l, ...a.problemes])]), a.description && setComment((c) => c || a.description.slice(0, 300)));
  const finish = () =>
    router.post(r.finish_url, { problemes: issues.join(","), commentaire: comment, ...(photo && issues.length ? { photo } : {}) }, { forceFormData: true, preserveScroll: true, onStart: () => setBusy(true), onFinish: () => setBusy(false) });

  return (
    <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} className="relative mt-5 overflow-hidden rounded-2xl bg-white/[0.08] p-4">
      <p className="font-semibold">Vous êtes arrivé à {r.to} ?</p>
      {r.problem_options.length > 0 && (
        <>
          <p className="mt-3 text-sm text-paper/70">Un souci avec le véhicule ? Prenez-le en photo ou touchez ce qui ne va pas, sinon terminez directement.</p>
          <PhotoPanne r={r} photo={photo} setPhoto={setPhoto} analyse={analyse} setAnalyse={setAnalyse} onResult={applyAnalyse} />
          <div className="mt-3 flex flex-wrap gap-2">
            {r.problem_options.map((o) => {
              const I = PROBLEM_ICONS[o.value] || Wrench;
              const on = issues.includes(o.value);
              const ia = analyse?.problemes.includes(o.value);
              return (
                <button
                  key={o.value}
                  type="button"
                  aria-pressed={on}
                  onClick={() => toggle(o.value)}
                  className={cn("flex cursor-pointer items-center gap-1.5 rounded-full border px-3.5 py-2 text-sm font-medium transition", on ? "border-coral bg-coral text-paper" : "border-white/15 text-paper/80 hover:bg-white/10")}
                >
                  <I className="size-4" /> {o.label}
                  {ia && <Sparkles className="size-3 opacity-80" aria-label="reconnu par l'IA" />}
                </button>
              );
            })}
          </div>
          <AnimatePresence>
            {issues.length > 0 && (
              <motion.textarea
                id={`panne-${r.id}`}
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: "auto" }}
                exit={{ opacity: 0, height: 0 }}
                rows={2}
                maxLength={300}
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                placeholder="Précisez si besoin (facultatif) : « le frein avant ne serre plus »…"
                className="mt-3 w-full resize-none rounded-xl border border-white/15 bg-white/[0.06] px-3 py-2 text-sm text-paper outline-none placeholder:text-paper/40 focus:border-lime"
              />
            )}
          </AnimatePresence>
        </>
      )}
      <div className="mt-4 flex flex-wrap justify-end gap-2">
        <Btn size="sm" variant="dark" className="border border-white/15" onClick={onCancel} disabled={busy}>
          Pas encore
        </Btn>
        <Btn size="sm" variant={issues.length ? "danger" : "lime"} onClick={finish} disabled={busy}>
          {busy && <Loader2 className="size-3.5 animate-spin" />}
          {issues.length ? "Terminer et signaler" : "Tout va bien, terminer"}
        </Btn>
      </div>
    </motion.div>
  );
}

/** Carte du trajet en cours : parcours, alertes dessus (avec vote) et « Signaler un problème ». */
function TripTraffic({ r, traffic }) {
  const { alertes, alerte_url, alert_types } = traffic;
  const stations = useMemo(
    () => [
      { id: "a", name: r.from, lat: r.from_pos[0], lng: r.from_pos[1] },
      { id: "b", name: r.to, lat: r.to_pos[0], lng: r.to_pos[1] },
    ],
    [r.id],
  );
  const [route, setRoute] = useState(null);
  const [reporting, setReporting] = useState(false);
  const [pos, setPos] = useState(null);

  useEffect(() => {
    let alive = true;
    routeBetween(stations[0], stations[1]).then((x) => alive && setRoute(x));
    return () => (alive = false);
  }, [stations]);

  const hits = useMemo(() => alertsOnRoute(route?.points, alertes), [route, alertes]);
  const close = () => (setReporting(false), setPos(null));

  return (
    <div className="relative mt-5">
      <div className="overflow-hidden rounded-2xl">
        <StationMap
          stations={stations}
          fromId="a"
          toId="b"
          route={route?.points}
          alertes={alertes}
          hitIds={hits.map((a) => a.id)}
          onMapClick={reporting ? (lat, lng) => setPos({ lat, lng }) : undefined}
          marker={reporting ? pos : null}
          markerLabel="Problème ici"
          className="h-56 sm:h-64"
        />
      </div>

      {hits.length > 0 ? (
        <div className="mt-3 rounded-2xl border border-coral/50 bg-coral/15 p-3">
          <p className="mb-2 flex items-center gap-2 text-sm font-semibold">
            <TriangleAlert className="size-4 text-coral" /> Sur votre parcours
          </p>
          <ul className="flex flex-col gap-2">
            {hits.map((a) => (
              <AlertRow key={a.id} a={a} canVote dark isNew={!!r.started && new Date(a.date) > new Date(r.started)} />
            ))}
          </ul>
        </div>
      ) : (
        route && (
          <p className="mt-3 flex items-center gap-2 text-sm text-lime">
            <Check className="size-4" /> Rien à signaler sur votre parcours.
          </p>
        )
      )}

      <div className="mt-3">
        {reporting ? (
          <AlertReporter position={pos} types={alert_types} url={alerte_url} dark onClose={close} />
        ) : (
          <button type="button" onClick={() => setReporting(true)} className="flex cursor-pointer items-center gap-2 rounded-full border border-white/15 px-4 py-2 text-sm text-paper/80 transition hover:bg-white/10">
            <TriangleAlert className="size-4 text-coral" /> Signaler un problème sur la route
          </button>
        )}
      </div>
    </div>
  );
}

function OngoingTrip({ r, traffic }) {
  const Icon = STATION_ICONS[r.type] || Bike;
  const [confirm, setConfirm] = useState(false);

  return (
    <motion.article initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease }} className="grain relative overflow-hidden rounded-[1.75rem] bg-deep p-6 text-paper">
      <div aria-hidden="true" className="absolute -right-16 -bottom-16 size-52 rounded-full bg-green/50 blur-3xl" />
      <div className="relative flex flex-wrap items-center justify-between gap-5">
        <div className="min-w-0">
          <p className="flex items-center gap-2 text-xs font-semibold tracking-[0.14em] text-lime uppercase">
            <span className="relative flex size-2.5">
              <span className="absolute inline-flex size-full animate-ping rounded-full bg-lime opacity-75" />
              <span className="relative inline-flex size-2.5 rounded-full bg-lime" />
            </span>
            En route · véhicule déverrouillé
          </p>
          <h3 className="mt-2 flex flex-wrap items-center gap-x-2.5 font-serif text-3xl leading-tight">
            {r.from} <ArrowRight className="size-6 text-lime" /> {r.to}
          </h3>
          <p className="mt-1.5 flex items-center gap-1.5 text-sm text-paper/60">
            <Icon className="size-4" /> {r.units} {r.type_label.toLowerCase()}
          </p>
        </div>
        <div className="text-right">
          <p className="text-xs text-paper/50">Depuis</p>
          <Elapsed since={r.started} className="font-serif text-5xl leading-none text-lime" />
        </div>
      </div>

      <TripTraffic r={r} traffic={traffic} />

      {confirm ? (
        <FinishForm r={r} onCancel={() => setConfirm(false)} />
      ) : (
        <div className="relative mt-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-white/[0.08] px-4 py-3">
          <p className="flex items-center gap-2 text-sm text-paper/80">
            <Flag className="size-4 shrink-0 text-lime" /> Garez le véhicule à {r.to}, puis terminez le trajet.
          </p>
          <Btn size="sm" variant="lime" icon={Flag} onClick={() => setConfirm(true)}>
            Terminer mon trajet
          </Btn>
        </div>
      )}
    </motion.article>
  );
}

function toLocal(iso) {
  const d = new Date(iso);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function EditForm({ r, onClose }) {
  const [date, setDate] = useState(toLocal(r.date));
  const [nombre, setNombre] = useState(r.units);
  const [busy, setBusy] = useState(false);
  const submit = (e) => {
    e.preventDefault();
    router.post(r.edit_url, { date_depart: date, nombre }, { forceFormData: true, preserveScroll: true, onStart: () => setBusy(true), onFinish: () => setBusy(false), onSuccess: onClose });
  };
  const INPUT = "mt-1.5 w-full rounded-xl border border-line bg-paper px-3 py-2 text-sm outline-none focus:border-green focus:ring-4 focus:ring-green/10";
  return (
    <form onSubmit={submit} className="flex w-full flex-wrap items-end gap-3 border-t border-line pt-4">
      <label className="min-w-[13rem] flex-1 text-xs font-semibold">
        Date et heure de départ
        <input id={`date-${r.id}`} type="datetime-local" value={date} onChange={(e) => setDate(e.target.value)} className={INPUT} required />
      </label>
      <label className="w-28 text-xs font-semibold">
        Unités
        <input id={`nombre-${r.id}`} type="number" min="1" value={nombre} onChange={(e) => setNombre(e.target.value)} className={INPUT} required />
      </label>
      <div className="flex gap-2">
        <Btn variant="ghost" size="sm" onClick={onClose} disabled={busy}>
          Fermer
        </Btn>
        <Btn type="submit" size="sm" disabled={busy}>
          {busy && <Loader2 className="size-3.5 animate-spin" />} Enregistrer
        </Btn>
      </div>
    </form>
  );
}

function Row({ r }) {
  const Icon = STATION_ICONS[r.type] || Bike;
  const now = useNow(15000);
  const [confirm, setConfirm] = useState(false);
  const [editing, setEditing] = useState(false);
  const [showQr, setShowQr] = useState(false);
  const [busy, setBusy] = useState(false);
  const cancel = () => router.post(r.cancel_url, {}, { preserveScroll: true, onStart: () => setBusy(true), onFinish: () => (setBusy(false), setConfirm(false)) });
  const active = r.upcoming && isActive(r, now);

  return (
    <article className={cn("flex flex-wrap items-center gap-5 rounded-[1.75rem] border bg-paper p-5", active ? "border-green shadow-[0_12px_40px_#087a5b1f]" : "border-line", !r.upcoming && "opacity-70")}>
      <div className={cn("w-20 shrink-0 rounded-2xl py-3 text-center leading-none", r.upcoming ? "bg-deep text-paper" : "bg-ink/5 text-ink")}>
        <b className="block font-serif text-3xl font-medium">{fmtDay(r.date)}</b>
        <span className={cn("mt-1 block text-[11px] font-semibold tracking-wide uppercase", r.upcoming ? "text-lime" : "text-muted")}>{fmtMonth(r.date)}</span>
      </div>
      <div className="min-w-0 flex-1">
        <div className="mb-1.5 flex flex-wrap items-center gap-2">
          <Badge tone={STATUS_TONE[r.status]} dot>
            {r.status_label}
          </Badge>
          {r.upcoming && <span className="text-xs font-medium text-green">{fmtRelative(r.date)}</span>}
        </div>
        <h3 className="flex flex-wrap items-center gap-x-2.5 font-serif text-2xl leading-tight font-medium">
          {r.from} <ArrowRight className="size-5 text-green" /> {r.to}
        </h3>
        <p className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
          <span className="capitalize">
            {fmtWeekday(r.date)} · {fmtTime(r.date)}
          </span>
          <span className="flex items-center gap-1.5">
            <Icon className="size-3.5" /> {r.type_label} · {r.units} unité{r.units > 1 ? "s" : ""}
          </span>
        </p>
        {r.reason && <p className="mt-1.5 rounded-xl bg-coral/10 px-3 py-2 text-[13px] text-[#8f3f20]">Annulée par la ville : {r.reason}</p>}
        {r.upcoming && (
          <p className={cn("mt-2 flex items-center gap-1.5 text-xs font-medium", active ? "text-green" : "text-muted")}>
            {active ? <ScanLine className="size-3.5" /> : <Lock className="size-3.5" />}
            {active ? `QR actif : scannez-le à ${r.from} pour déverrouiller` : `Votre QR s'active à ${fmtTime(r.opens)}`}
          </p>
        )}
        {r.status === "terminee" && r.duration && (
          <p className="mt-2 flex items-center gap-1.5 text-xs font-medium text-green">
            <Timer className="size-3.5" /> Trajet terminé en {r.duration} min
          </p>
        )}
        {r.panne && (
          <p className="mt-1 flex items-center gap-1.5 text-xs font-medium text-[#b4532f]">
            <Wrench className="size-3.5" /> Panne signalée : {r.panne.join(", ").toLowerCase()}. Merci !
          </p>
        )}
      </div>
      {r.status === "confirmee" &&
        (confirm ? (
          <div className="flex items-center gap-2">
            <Btn variant="ghost" size="sm" onClick={() => setConfirm(false)} disabled={busy}>
              Garder
            </Btn>
            <Btn variant="danger" size="sm" onClick={cancel} disabled={busy}>
              {busy && <Loader2 className="size-3.5 animate-spin" />} Oui, annuler
            </Btn>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            {r.upcoming && (
              <Btn variant={active ? "primary" : "dark"} size="sm" icon={QrCode} onClick={() => setShowQr(true)}>
                Mon QR
              </Btn>
            )}
            {r.editable && !editing && (
              <Btn variant="soft" size="sm" icon={Pencil} onClick={() => setEditing(true)}>
                Modifier
              </Btn>
            )}
            <Btn variant="ghost" size="sm" onClick={() => setConfirm(true)}>
              Annuler
            </Btn>
          </div>
        ))}
      {editing && <EditForm r={r} onClose={() => setEditing(false)} />}
      <AnimatePresence>{showQr && <QrTicket r={r} onClose={() => setShowQr(false)} />}</AnimatePresence>
    </article>
  );
}

export default function Reservations({ reservations, alertes, alerte_url, alert_types }) {
  const { urls } = usePage().props;
  const ongoing = reservations.filter((r) => r.ongoing);
  const upcoming = reservations.filter((r) => r.upcoming).reverse(); // la plus proche en premier
  const past = reservations.filter((r) => !r.upcoming && !r.ongoing);
  const live = ongoing.length > 0 || upcoming.length > 0;

  // Quand la borne déverrouille le véhicule, la réservation passe « En route » sur le téléphone sans recharger.
  useEffect(() => {
    if (!live) return;
    const t = setInterval(() => router.reload({ only: ["reservations", "alertes"], preserveState: true, preserveScroll: true }), 5000);
    return () => clearInterval(t);
  }, [live]);

  return (
    <>
      <Head title="Mes réservations" />
      <PageHeader eyebrow="Mobilité" title="Mes réservations" subtitle="Vos départs à venir et passés." icon={CalendarCheck}>
        <Btn href={urls.mobilite} arrow size="lg">
          Trouver une station
        </Btn>
      </PageHeader>

      {reservations.length === 0 ? (
        <EmptyState icon={CalendarCheck} title="Aucune réservation" text="Trouvez une station pour planifier votre prochain trajet.">
          <Btn href={urls.mobilite} arrow>
            Voir les stations
          </Btn>
        </EmptyState>
      ) : (
        <div className="flex flex-col gap-10">
          {ongoing.length > 0 && (
            <section className="flex flex-col gap-3">
              {ongoing.map((r) => (
                <OngoingTrip key={r.id} r={r} traffic={{ alertes, alerte_url, alert_types }} />
              ))}
            </section>
          )}
          {upcoming.length > 0 && (
            <section>
              <h2 className="mb-4 flex items-center gap-2.5 font-serif text-2xl">
                À venir <span className="rounded-full bg-lime px-2 py-0.5 font-sans text-xs font-bold text-deep">{upcoming.length}</span>
              </h2>
              <div className="flex flex-col gap-3">
                {upcoming.map((r) => (
                  <Row key={r.id} r={r} />
                ))}
              </div>
            </section>
          )}
          {past.length > 0 && (
            <section>
              <h2 className="mb-4 font-serif text-2xl text-muted">Historique</h2>
              <div className="flex flex-col gap-3">
                {past.map((r) => (
                  <Row key={r.id} r={r} />
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </>
  );
}

Reservations.layout = appLayout;
