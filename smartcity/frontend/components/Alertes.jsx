// Alertes trafic : une alerte (avec « Toujours là » / « C'est fini ») et le panneau pour en signaler une.
import { useState } from "react";
import { router, usePage } from "@inertiajs/react";
import { Bike, Check, LoaderCircle, MapPin, Trash2, X } from "lucide-react";
import { alertColor, alertEmoji, alertTitle } from "../lib/alertes";
import { Btn, STATION_ICONS, cn, fmtRelative } from "../lib/ui";

const MODE_LABEL = { velo: "vélo", trottinette: "trottinette", scooter: "scooter", bus: "bus" };

function post(url, data, setBusy, onSuccess) {
  router.post(url, data, { forceFormData: true, preserveScroll: true, preserveState: true, onStart: () => setBusy(true), onFinish: () => setBusy(false), onSuccess });
}

/** Une alerte. `dark` : sur fond vert foncé. `isNew` : apparue pendant le trajet. */
export function AlertRow({ a, canVote = false, dark = false, isNew = false }) {
  const { url } = usePage();
  const [busy, setBusy] = useState(false);
  const vote = (v) => post(a.vote_url, { vote: v, next: url }, setBusy);
  const muted = dark ? "text-paper/60" : "text-muted";

  return (
    <li className={cn("flex flex-wrap items-center gap-3 rounded-2xl p-3", dark ? "bg-white/[0.07]" : "bg-pale")}>
      <span className="grid size-10 shrink-0 place-items-center rounded-full border-[3px] bg-paper text-lg" style={{ borderColor: alertColor(a) }}>
        {alertEmoji(a)}
      </span>
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-2 text-sm font-semibold">
          {alertTitle(a)}
          {isNew && <span className="rounded-full bg-coral px-2 py-0.5 text-[10px] font-bold tracking-wide text-paper uppercase">Nouveau</span>}
          {a.by_admin && <span className={cn("text-xs font-normal", muted)}>· par la ville</span>}
        </p>
        <p className={cn("mt-0.5 flex flex-wrap items-center gap-x-2 text-xs", muted)}>
          {fmtRelative(a.date)}
          {a.confirmations > 0 && <span>· confirmé par {a.confirmations}</span>}
          <span className="flex items-center gap-1">
            · gêne :
            {a.affects.map((m) => {
              const I = STATION_ICONS[m] || Bike;
              return <I key={m} className="size-3.5" aria-label={MODE_LABEL[m]} />;
            })}
          </span>
        </p>
      </div>
      <div className="flex items-center gap-1.5">
        {canVote && !a.mine && (
          <>
            <button
              type="button"
              disabled={busy}
              onClick={() => vote("confirme")}
              className={cn(
                "flex cursor-pointer items-center gap-1 rounded-full border px-3 py-1.5 text-xs font-semibold transition disabled:opacity-60",
                a.my_vote === "confirme" ? "border-coral bg-coral text-paper" : dark ? "border-white/15 hover:bg-white/10" : "border-line bg-paper hover:border-ink/30",
              )}
            >
              Toujours là
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => vote("fini")}
              className={cn(
                "flex cursor-pointer items-center gap-1 rounded-full border px-3 py-1.5 text-xs font-semibold transition disabled:opacity-60",
                a.my_vote === "fini" ? "border-green bg-green text-paper" : dark ? "border-white/15 hover:bg-white/10" : "border-line bg-paper hover:border-ink/30",
              )}
            >
              <Check className="size-3.5" /> C'est fini
            </button>
          </>
        )}
        {a.mine && !a.delete_url && (
          <button type="button" disabled={busy} onClick={() => vote("fini")} className={cn("cursor-pointer rounded-full px-3 py-1.5 text-xs font-semibold", dark ? "hover:bg-white/10" : "hover:bg-paper")}>
            C'est fini
          </button>
        )}
        {a.delete_url && (
          <button type="button" disabled={busy} onClick={() => post(a.delete_url, { next: url }, setBusy)} title="Retirer de la carte" className="grid size-8 cursor-pointer place-items-center rounded-full text-muted hover:bg-coral/10 hover:text-[#b4532f]">
            {busy ? <LoaderCircle className="size-4 animate-spin" /> : <Trash2 className="size-4" />}
          </button>
        )}
      </div>
    </li>
  );
}

/** Panneau « Signaler un problème » : l'emplacement se choisit en touchant la carte. */
export function AlertReporter({ position, types, durations = [], url, dark = false, onClose }) {
  const page = usePage();
  const [type, setType] = useState(null);
  const [level, setLevel] = useState("bloque");
  const [duration, setDuration] = useState(durations[0]?.value || "");
  const [busy, setBusy] = useState(false);
  const muted = dark ? "text-paper/60" : "text-muted";

  const submit = () =>
    post(url, { type, niveau: level, lat: position.lat.toFixed(6), lng: position.lng.toFixed(6), duree: duration, next: page.url }, setBusy, onClose);

  return (
    <div className={cn("rounded-2xl p-4", dark ? "bg-white/[0.08]" : "border border-line bg-paper")}>
      <div className="flex items-start justify-between gap-3">
        <p className={cn("flex items-center gap-2 text-sm font-semibold", position ? "" : "animate-pulse")}>
          <MapPin className={cn("size-4", dark ? "text-lime" : "text-green")} />
          {position ? "Emplacement choisi. Quel est le problème ?" : "Touchez la carte à l'endroit du problème."}
        </p>
        <button type="button" aria-label="Fermer" onClick={onClose} className={cn("grid size-7 shrink-0 cursor-pointer place-items-center rounded-full", dark ? "hover:bg-white/10" : "hover:bg-ink/5")}>
          <X className="size-4" />
        </button>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2">
        {types.map((t) => {
          const on = type === t.value;
          return (
            <button
              key={t.value}
              type="button"
              aria-pressed={on}
              onClick={() => setType(t.value)}
              className={cn(
                "flex cursor-pointer items-center gap-2 rounded-2xl border-2 px-3 py-2.5 text-left text-sm font-semibold transition",
                on ? "border-coral bg-coral/15" : dark ? "border-white/10 hover:border-white/30" : "border-line hover:border-ink/25",
              )}
            >
              <span className="text-lg">{alertEmoji({ type: t.value })}</span> {t.label}
            </button>
          );
        })}
      </div>

      {type === "bouchon" && (
        <div className="mt-3 flex gap-2">
          {[
            ["ralenti", "🟠 Ça ralentit"],
            ["bloque", "🔴 C'est bloqué"],
          ].map(([v, label]) => (
            <button
              key={v}
              type="button"
              aria-pressed={level === v}
              onClick={() => setLevel(v)}
              className={cn("flex-1 cursor-pointer rounded-full border px-3 py-2 text-sm font-medium transition", level === v ? (dark ? "border-lime bg-lime text-deep" : "border-deep bg-deep text-paper") : dark ? "border-white/15" : "border-line")}
            >
              {label}
            </button>
          ))}
        </div>
      )}

      {durations.length > 0 && (
        <label className={cn("mt-3 flex items-center gap-2 text-sm", muted)}>
          Affichée pendant
          <select id="alerte-duree" value={duration} onChange={(e) => setDuration(e.target.value)} className="rounded-xl border border-line bg-paper px-2 py-1.5 text-sm text-ink">
            {durations.map((d) => (
              <option key={d.value} value={d.value}>
                {d.label}
              </option>
            ))}
          </select>
        </label>
      )}

      <Btn variant={dark ? "lime" : "primary"} size="sm" className="mt-4 w-full" disabled={!position || !type || busy} onClick={submit}>
        {busy && <LoaderCircle className="size-3.5 animate-spin" />} Signaler
      </Btn>
      {type && <p className={cn("mt-2 text-center text-xs", muted)}>Gêne : {types.find((t) => t.value === type).affects.map((m) => MODE_LABEL[m]).join(", ")}</p>}
    </div>
  );
}
