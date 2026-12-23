// Localisation du citoyen, posée sur la carte comme dans une app de cartographie :
// - MapLocator : barre « chercher un lieu + me localiser » flottante en haut de la carte, rayon et résumé en bas ;
// - NearbyStrip : rangée compacte des stations proches, sous la carte.
import { useEffect, useRef, useState } from "react";
import { Bike, Loader2, LocateFixed, MapPin, Search, TriangleAlert, X } from "lucide-react";
import { haversineKm } from "../lib/alertes";
import { STATION_ICONS, cn } from "../lib/ui";

export const RAYONS = [1, 3, 5, 10, 25];

const fmtKm = (km) => (km < 1 ? `${Math.round(km * 1000)} m` : `${km.toFixed(1).replace(".", ",")} km`);

/** Stations triées par distance au citoyen, avec la distance en km. */
export function byDistance(stations, me) {
  return stations.map((s) => ({ ...s, km: haversineKm(me, s) })).sort((a, b) => a.km - b.km);
}

/** Lieux en Tunisie (OpenStreetMap Nominatim, gratuit) : pour se placer sans GPS. */
function usePlaces(q) {
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    if (q.trim().length < 3) return setResults([]);
    const ctrl = new AbortController();
    const t = setTimeout(async () => {
      setLoading(true);
      try {
        const url = `https://nominatim.openstreetmap.org/search?format=json&limit=5&countrycodes=tn&accept-language=fr&q=${encodeURIComponent(q)}`;
        const data = await (await fetch(url, { signal: ctrl.signal })).json();
        setResults(data.map((d) => ({ lat: +d.lat, lng: +d.lon, name: d.display_name.split(",")[0], detail: d.display_name.split(",").slice(1, 3).join(",") })));
      } catch {
        /* recherche annulée ou hors ligne */
      } finally {
        setLoading(false);
      }
    }, 350);
    return () => (clearTimeout(t), ctrl.abort());
  }, [q]);
  return { results, loading };
}

export function MapLocator({ stations, me, radiusKm, onRadius, onLocate, onPlace, onClear, locating, error }) {
  const [q, setQ] = useState("");
  const [focus, setFocus] = useState(false);
  const [hideWarn, setHideWarn] = useState(false);
  const { results, loading } = usePlaces(q);
  const box = useRef(null);

  useEffect(() => setHideWarn(false), [me?.lat, me?.lng]);
  useEffect(() => {
    const close = (e) => box.current && !box.current.contains(e.target) && setFocus(false);
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, []);

  const inside = me ? byDistance(stations, me).filter((s) => s.km <= radiusKm) : [];
  const units = inside.reduce((n, s) => n + s.units, 0);
  // Sans GPS (PC), le navigateur devine la position par la connexion Internet : elle peut être fausse de plusieurs km.
  const approx = me?.source === "gps" && me.accuracy > 1000 && !hideWarn;
  const pick = (r) => (onPlace({ lat: r.lat, lng: r.lng, source: "recherche", label: r.name }), setQ(""), setFocus(false));

  return (
    <div className="pointer-events-none absolute inset-0 z-[500] flex flex-col justify-between p-3 pl-14">
      {/* Haut : recherche + localisation */}
      <div ref={box} className="pointer-events-auto ml-auto w-full max-w-sm">
        <div className="flex items-center gap-1 rounded-full bg-paper/95 p-1 pl-3.5 shadow-[0_8px_28px_#0b2a2333] ring-1 ring-black/5 backdrop-blur">
          {loading ? <Loader2 className="size-4 shrink-0 animate-spin text-muted" /> : <Search className="size-4 shrink-0 text-muted" />}
          <input
            value={q}
            onChange={(e) => (setQ(e.target.value), setFocus(true))}
            onFocus={() => setFocus(true)}
            onKeyDown={(e) => e.key === "Enter" && results[0] && pick(results[0])}
            placeholder={me?.label ? `Près de ${me.label}` : "Chercher un lieu…"}
            aria-label="Chercher un lieu"
            className="min-w-0 flex-1 bg-transparent px-1.5 py-1.5 text-sm outline-none placeholder:text-muted"
          />
          {me && (
            <button type="button" onClick={onClear} aria-label="Effacer ma position" title="Effacer ma position" className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-full text-muted hover:bg-ink/5 hover:text-ink">
              <X className="size-4" />
            </button>
          )}
          <button
            type="button"
            onClick={onLocate}
            disabled={locating}
            aria-label="Me localiser"
            title="Me localiser"
            className={cn("grid size-9 shrink-0 cursor-pointer place-items-center rounded-full transition", me?.source === "gps" ? "bg-[#2f7fe0] text-white" : "bg-[#2f7fe0]/10 text-[#2f7fe0] hover:bg-[#2f7fe0] hover:text-white")}
          >
            {locating ? <Loader2 className="size-4 animate-spin" /> : <LocateFixed className="size-4" />}
          </button>
        </div>

        {focus && results.length > 0 && (
          <ul className="mt-2 overflow-hidden rounded-2xl bg-paper shadow-[0_14px_40px_#0b2a2333] ring-1 ring-black/5">
            {results.map((r, i) => (
              <li key={i}>
                <button type="button" onClick={() => pick(r)} className="flex w-full cursor-pointer items-start gap-2.5 px-4 py-2.5 text-left hover:bg-mint/50">
                  <MapPin className="mt-0.5 size-4 shrink-0 text-[#2f7fe0]" />
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-semibold">{r.name}</span>
                    <span className="block truncate text-xs text-muted">{r.detail}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}

        {(approx || error) && !focus && (
          <div className="mt-2 flex items-start gap-2 rounded-2xl bg-[#fff8e6]/95 px-3 py-2 text-xs leading-snug text-[#7a560a] shadow-[0_8px_24px_#0b2a2322] ring-1 ring-amber-200 backdrop-blur">
            <TriangleAlert className="mt-px size-3.5 shrink-0" />
            <span className="flex-1">{error || `Position approximative (à ${fmtKm(me.accuracy / 1000)} près). Glissez le point bleu ou cherchez votre ville.`}</span>
            {approx && (
              <button type="button" onClick={() => setHideWarn(true)} aria-label="Fermer" className="cursor-pointer rounded-full p-0.5 hover:bg-amber-100">
                <X className="size-3.5" />
              </button>
            )}
          </div>
        )}
      </div>

      {/* Bas : rayon + résumé, une fois localisé */}
      {me && (
        <div className="pointer-events-auto -ml-11 flex w-fit max-w-full flex-wrap items-center gap-x-3 gap-y-1.5 rounded-2xl bg-deep/90 p-1.5 pr-3.5 text-paper shadow-[0_10px_30px_#0b2a2340] backdrop-blur">
          <div role="radiogroup" aria-label="Rayon de recherche" className="flex rounded-xl bg-white/10 p-0.5">
            {RAYONS.map((r) => (
              <button
                key={r}
                type="button"
                role="radio"
                aria-checked={r === radiusKm}
                onClick={() => onRadius(r)}
                className={cn("cursor-pointer whitespace-nowrap rounded-[10px] px-2 py-1 text-xs font-semibold transition sm:px-2.5", r === radiusKm ? "bg-lime text-deep" : "text-paper/70 hover:text-paper")}
              >
                {r} km
              </button>
            ))}
          </div>
          <span className="whitespace-nowrap px-1 text-xs text-paper/80">
            {inside.length ? (
              <>
                <b className="text-paper">{inside.length}</b> station{inside.length > 1 && "s"} · <b className="text-paper">{units}</b> véhicule{units > 1 && "s"}
              </>
            ) : (
              "Aucune station dans ce rayon"
            )}
          </span>
        </div>
      )}
    </div>
  );
}

export function NearbyStrip({ stations, me, radiusKm, onRadius, onStart }) {
  if (!me) return null;
  const sorted = byDistance(stations, me);
  const inside = sorted.filter((s) => s.km <= radiusKm);
  const nearest = sorted[0];

  if (!inside.length)
    return nearest ? (
      <div className="mx-2 mt-2 flex flex-wrap items-center gap-2 rounded-2xl bg-ink/[0.04] px-3.5 py-2.5 text-[13px]">
        <MapPin className="size-4 text-[#2f7fe0]" />
        <span className="flex-1">
          Station la plus proche : <b>{nearest.name}</b> à {fmtKm(nearest.km)}
        </span>
        <button type="button" onClick={() => onRadius(RAYONS.find((r) => r >= nearest.km) || Math.ceil(nearest.km))} className="cursor-pointer rounded-full bg-deep px-3 py-1 text-xs font-semibold text-paper hover:bg-green">
          Élargir
        </button>
      </div>
    ) : null;

  return (
    <div className="-mx-0.5 mt-2 flex snap-x gap-2 overflow-x-auto px-2.5 pb-1 [scrollbar-width:thin]">
      {inside.map((s, i) => (
        <div key={s.id} className={cn("flex w-56 shrink-0 snap-start items-center gap-3 rounded-2xl border p-2.5 pl-3", i === 0 ? "border-green/40 bg-mint/50" : "border-line bg-paper")}>
          <div className="min-w-0 flex-1">
            <p className="flex items-center gap-1.5 text-[13px] font-semibold">
              <span className="truncate">{s.name}</span>
              <span className="shrink-0 text-[11px] font-bold text-[#2f7fe0]">{fmtKm(s.km)}</span>
            </p>
            <div className="mt-1 flex flex-wrap gap-1">
              {s.transports.filter((t) => t.units > 0).length === 0 && <span className="text-[11px] text-muted">Vide</span>}
              {s.transports
                .filter((t) => t.units > 0)
                .map((t) => {
                  const Icon = STATION_ICONS[t.type] || Bike;
                  return (
                    <span key={t.id} title={t.type_label} className="flex items-center gap-0.5 text-[11px] font-medium text-muted">
                      <Icon className="size-3" /> {t.units}
                    </span>
                  );
                })}
            </div>
          </div>
          {onStart && s.units > 0 && (
            <button type="button" onClick={() => onStart(s.id)} title={`Partir de ${s.name}`} className="shrink-0 cursor-pointer rounded-full bg-deep px-3 py-1.5 text-xs font-semibold text-paper transition hover:bg-green">
              Partir
            </button>
          )}
        </div>
      ))}
    </div>
  );
}
