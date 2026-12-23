// Disponibilité prévue (IA, sprint 3) : combien de véhicules il restera dans la station de départ à l'heure choisie,
// avec une fourchette, l'affluence de ce créneau et l'évolution heure par heure jusque-là.
import { useEffect, useState } from "react";
import { Bike, Info, Loader2, Sparkles, TrendingUp, TriangleAlert } from "lucide-react";
import { STATION_ICONS, cn } from "../lib/ui";

const PLURIEL = { velo: "vélos", trottinette: "trottinettes", scooter: "scooters", bus: "bus" };
const SINGULIER = { velo: "vélo", trottinette: "trottinette", scooter: "scooter", bus: "bus" };
const nom = (type, n) => (n > 1 ? PLURIEL[type] : SINGULIER[type]) || type;

const NIVEAU = {
  large: { tone: "text-lime", bar: "bg-lime", ring: "ring-lime/25 bg-lime/[0.07]", text: "Large choix à cette heure." },
  juste: { tone: "text-[#f6c25b]", bar: "bg-[#f6c25b]", ring: "ring-[#f6c25b]/30 bg-[#f6c25b]/[0.08]", text: "Ça risque d'être juste : réservez dès maintenant." },
  rupture: { tone: "text-coral", bar: "bg-coral", ring: "ring-coral/35 bg-coral/[0.1]", text: "Risque de rupture : essayez une autre heure ou une station proche." },
};

function quandLisible(iso) {
  const d = new Date(iso);
  const auj = new Date();
  const demain = new Date(auj.getFullYear(), auj.getMonth(), auj.getDate() + 1);
  const heure = d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }).replace(":", "h");
  if (d.toDateString() === auj.toDateString()) return `aujourd'hui à ${heure}`;
  if (d.toDateString() === demain.toDateString()) return `demain à ${heure}`;
  return `${d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" })} à ${heure}`;
}

/** Évolution prévue heure par heure (barres), la dernière barre est l'heure choisie. */
function Profil({ points, niveau }) {
  if (points.length < 2) return null;
  const max = Math.max(1, ...points.map((p) => p.dispo));
  return (
    <div className="mt-3">
      <div className="flex h-10 items-end gap-[3px]" aria-hidden="true">
        {points.map((p, i) => (
          <div
            key={i}
            title={`${p.heure} : environ ${Math.round(p.dispo)}`}
            className={cn("min-h-[3px] flex-1 rounded-t-[3px] transition-all", i === points.length - 1 ? NIVEAU[niveau].bar : "bg-white/20")}
            style={{ height: `${Math.max(8, (p.dispo / max) * 100)}%` }}
          />
        ))}
      </div>
      <div className="mt-1 flex justify-between text-[10px] text-paper/40">
        <span>{points[0].heure}</span>
        <span>{points[points.length - 1].heure}</span>
      </div>
    </div>
  );
}

export default function AvailabilityForecast({ url, station, type, date, count = 1 }) {
  const [state, setState] = useState({ loading: false, data: null, error: "" });

  useEffect(() => {
    if (!url || !station || !date) return setState({ loading: false, data: null, error: "" });
    const ctrl = new AbortController();
    setState((s) => ({ ...s, loading: true, error: "" }));
    const t = setTimeout(async () => {
      try {
        const r = await fetch(`${url}?${new URLSearchParams({ station, quand: date, nombre: count })}`, { signal: ctrl.signal });
        const data = await r.json();
        setState({ loading: false, data: r.ok ? data : null, error: r.ok ? "" : data.erreur || "Prévision indisponible." });
      } catch (e) {
        if (e.name !== "AbortError") setState({ loading: false, data: null, error: "Prévision indisponible." });
      }
    }, 300);
    return () => (clearTimeout(t), ctrl.abort());
  }, [url, station, date, count]);

  if (!date) return null;
  const { loading, data, error } = state;
  const p = data?.types.find((x) => x.type === type);
  const autres = data?.types.filter((x) => x.type !== type && x.prevu > 0) || [];

  return (
    <div aria-live="polite" className={cn("mt-5 rounded-2xl p-4 ring-1 transition-colors", p ? NIVEAU[p.niveau].ring : "bg-white/[0.05] ring-white/10")}>
      <p className="flex items-center gap-1.5 text-[11px] font-semibold tracking-[0.12em] text-paper/55 uppercase">
        <Sparkles className="size-3.5 text-lime" /> Disponibilité prévue
        {loading && <Loader2 className="ml-auto size-3.5 animate-spin" />}
      </p>

      {error && !loading && <p className="mt-2 text-sm text-paper/60">{error}</p>}

      {p && (
        <>
          <div className="mt-2.5 flex items-start gap-3">
            {(() => {
              const Icon = STATION_ICONS[p.type] || Bike;
              return (
                <span className={cn("grid size-11 shrink-0 place-items-center rounded-2xl bg-white/[0.08]", NIVEAU[p.niveau].tone)}>
                  <Icon className="size-5" />
                </span>
              );
            })()}
            <div className="min-w-0">
              <p className="text-[15px] leading-snug text-paper/85">
                {quandLisible(data.quand).replace(/^./, (c) => c.toUpperCase())}, il devrait rester{" "}
                <b className={cn("text-xl", NIVEAU[p.niveau].tone)}>
                  {p.prevu} {nom(p.type, p.prevu)}
                </b>
                {p.haut > p.bas && (
                  <span className="text-paper/55">
                    {" "}
                    (entre {p.bas} et {p.haut})
                  </span>
                )}
                .
              </p>
              <p className="mt-1 flex items-center gap-1.5 text-[13px] text-paper/70">
                {p.niveau !== "large" && <TriangleAlert className={cn("size-3.5 shrink-0", NIVEAU[p.niveau].tone)} />}
                {NIVEAU[p.niveau].text}
              </p>
            </div>
          </div>

          <div className="mt-3 flex flex-wrap gap-1.5 text-[11px] font-semibold">
            {p.affluence === "forte" && (
              <span className="flex items-center gap-1 rounded-full bg-coral/20 px-2.5 py-1 text-[#ffb59a]">
                <TrendingUp className="size-3" /> Heure de pointe
              </span>
            )}
            {p.affluence === "calme" && <span className="rounded-full bg-white/10 px-2.5 py-1 text-paper/70">Heure calme</span>}
            {p.detail.retours_connus > 0 && (
              <span className="rounded-full bg-white/10 px-2.5 py-1 text-paper/70">
                +{p.detail.retours_connus} en route vers la station
              </span>
            )}
            <span className="rounded-full bg-white/10 px-2.5 py-1 text-paper/70">Maintenant : {p.actuel} disponible{p.actuel > 1 && "s"}</span>
          </div>

          <Profil points={p.profil} niveau={p.niveau} />

          {autres.length > 0 && (
            <p className="mt-3 text-xs text-paper/55">
              Aussi prévu : {autres.map((x) => `${x.prevu} ${nom(x.type, x.prevu)}`).join(" · ")}
            </p>
          )}
          {p.confiance === "faible" && (
            <p className="mt-2 flex items-start gap-1.5 text-xs text-paper/50">
              <Info className="mt-px size-3.5 shrink-0" /> Station récente : peu de trajets passés, prévision approximative.
            </p>
          )}
        </>
      )}
    </div>
  );
}
