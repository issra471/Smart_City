// Animaux : carte de tous les signalements (animaux en difficulté + observations) et liste filtrable.
import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Head, Link, router, usePage } from "@inertiajs/react";
import { AlertCircle, ArrowUpRight, Award, Binoculars, Clock3, LoaderCircle, LocateFixed, MapPin, MessageCircle, PawPrint, Plus, RotateCcw, Search, ShieldCheck, Siren, X } from "lucide-react";
import SupportButton from "../../components/SupportButton";
import { UrgenceIABadge } from "../../components/OrientationIA";
import ProgressStepper from "../../components/ProgressStepper";
import VolunteerAction from "../../components/VolunteerAction";
import { appLayout } from "../../layouts/AppShell";
import { ANIMAL_ICONS, Badge, Btn, CASE_ICONS, Chips, EmptyState, OBSERVATION_COLOR, PageHeader, REPORT_COLORS, STATUS_TONE, animalColor, cn, fmtRelative } from "../../lib/ui";

const ReportMap = lazy(() => import("../../components/ReportMap"));
const iconFor = (a) => ANIMAL_ICONS[a.animal] || PawPrint;

const RADIUS_STEPS = [
  { value: 500, label: "500 m" },
  { value: 1000, label: "1 km" },
  { value: 3000, label: "3 km" },
  { value: null, label: "Tout" },
];
const fmtDistance = (m) => (m == null ? "" : m < 1000 ? `à ${Math.round(m)} m` : `à ${(m / 1000).toFixed(1).replace(".", ",")} km`);
const fmtRadius = (r) => (r == null ? "Tout" : r < 1000 ? `${r} m` : `${r / 1000} km`);

export function SeenButton({ a, size }) {
  if (!a.urgent) return null;
  return <SupportButton r={a} size={size} label="Je l'ai vu aussi" doneLabel="Vu aussi" title="J'ai vu le même animal" />;
}

export function CaseBadge({ a }) {
  const I = CASE_ICONS[a.case];
  if (a.urgent)
    return (
      <Badge tone="coral">
        {I && <I className="size-3" />} {a.case_label}
      </Badge>
    );
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-[#3a7bb8]/12 px-2.5 py-1 text-[11px] font-semibold tracking-wide whitespace-nowrap text-[#2c5f8f]">
      {I && <I className="size-3" />} {a.case_label}
    </span>
  );
}

function Card({ a, selected, onSelect }) {
  const Icon = iconFor(a);
  const ref = useRef(null);
  useEffect(() => {
    if (selected) ref.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [selected]);
  return (
    <article
      ref={ref}
      onClick={() => onSelect(a.id)}
      className={cn("flex cursor-pointer gap-4 rounded-[1.5rem] border bg-paper p-4 transition hover:shadow-[0_16px_40px_#15362e14]", selected ? "border-deep ring-2 ring-lime" : "border-line")}
    >
      {a.photo ? (
        <img src={a.photo} alt="" className="size-16 shrink-0 rounded-2xl object-cover sm:size-20" />
      ) : (
        <span className="grid size-16 shrink-0 place-items-center rounded-2xl text-paper sm:size-20" style={{ background: animalColor(a) }}>
          <Icon className="size-8" />
        </span>
      )}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-1.5">
          <CaseBadge a={a} />
          {a.urgent && <Badge tone={STATUS_TONE[a.status]} dot>{a.status_label}</Badge>}
          {a.ia_urgency && <UrgenceIABadge urgence={a.ia_urgency} />}
          {a.result_label && <Badge tone="green">{a.result_label}</Badge>}
          {a.volunteer_count > 0 && (
            <Badge tone="lime">
              {a.volunteer_count} volontaire{a.volunteer_count > 1 ? "s" : ""} en route
            </Badge>
          )}
          {a.distance_m != null && (
            <Badge tone="green">
              <MapPin className="size-3" /> {fmtDistance(a.distance_m)}
            </Badge>
          )}
          {a.mine && <Badge tone="ink">Le mien</Badge>}
        </div>
        <h3 className="mt-1.5 truncate font-serif text-xl leading-tight font-medium">
          {a.title}
          {a.count > 1 && <span className="ml-1.5 font-sans text-sm text-muted">×{a.count}</span>}
        </h3>
        <p className="mt-0.5 truncate text-[13px] text-muted">
          {a.animal_label}
          {a.address && ` · ${a.address}`}
        </p>
        <ProgressStepper stepper={a.stepper} compact />
        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
          <span className="flex flex-wrap items-center gap-2 text-xs text-muted">
            <span className="flex items-center gap-1">
              <Clock3 className="size-3" /> vu {fmtRelative(a.seen_at)}
            </span>
            <span className="flex items-center gap-1" title={`${a.comments_count || 0} commentaire${(a.comments_count || 0) > 1 ? "s" : ""}`}>
              <MessageCircle className="size-3" /> {a.comments_count || 0}
            </span>
            {a.partner && a.urgent && !["resolu", "rejete"].includes(a.status) && <span>· {a.partner}</span>}
          </span>
          <div className="flex flex-wrap items-center gap-2">
            <VolunteerAction a={a} />
            <SeenButton a={a} />
            <Link href={a.url} onClick={(e) => e.stopPropagation()} className="flex items-center gap-1 rounded-full px-2.5 py-1.5 text-[13px] font-semibold text-green hover:bg-mint">
              Détail <ArrowUpRight className="size-3.5" />
            </Link>
          </div>
        </div>
      </div>
    </article>
  );
}

export default function AnimalList({ items, animals, statuses, geo = {}, create_url, manage_url, badges_summary }) {
  const { auth, urls } = usePage().props;
  const [kind, setKind] = useState(""); // "" | urgent | observation
  const [status, setStatus] = useState("");
  const [animal, setAnimal] = useState("");
  const [mineOnly, setMineOnly] = useState(false);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(null);
  const [locating, setLocating] = useState(false);
  const [geoError, setGeoError] = useState("");
  const [coords, setCoords] = useState(() => (geo?.active ? { lat: geo.lat, lng: geo.lng } : null));
  const [radiusIdx, setRadiusIdx] = useState(() => {
    const idx = RADIUS_STEPS.findIndex((s) => s.value === (geo?.rayon ?? null));
    return idx >= 0 ? idx : 1;
  });
  const debounceRef = useRef(null);

  useEffect(() => {
    if (geo?.active) {
      setCoords({ lat: geo.lat, lng: geo.lng });
      const idx = RADIUS_STEPS.findIndex((s) => s.value === (geo.rayon ?? null));
      if (idx >= 0) setRadiusIdx(idx);
    } else {
      setCoords(null);
    }
  }, [geo?.active, geo?.lat, geo?.lng, geo?.rayon]);

  useEffect(() => () => clearTimeout(debounceRef.current), []);

  const applyGeoQuery = (nextCoords, nextRadius, immediate = false) => {
    clearTimeout(debounceRef.current);
    const run = () => {
      const params = nextCoords
        ? {
            lat: Number(nextCoords.lat).toFixed(6),
            lng: Number(nextCoords.lng).toFixed(6),
            ...(nextRadius != null ? { rayon: nextRadius } : {}),
          }
        : {};
      router.get(window.location.pathname, params, {
        preserveState: true,
        preserveScroll: true,
        only: ["items", "geo"],
        replace: true,
      });
    };
    if (immediate) run();
    else debounceRef.current = setTimeout(run, 180);
  };

  const locateMe = () => {
    setGeoError("");
    if (!navigator.geolocation) {
      setGeoError("La géolocalisation n'est pas compatible avec ce navigateur.");
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLocating(false);
        const nextCoords = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        const idx = geo?.active ? radiusIdx : 1;
        setCoords(nextCoords);
        setRadiusIdx(idx);
        applyGeoQuery(nextCoords, RADIUS_STEPS[idx].value, true);
      },
      (err) => {
        setLocating(false);
        if (err?.code === 1) setGeoError("Permission de localisation refusée. Autorisez l'accès dans votre navigateur.");
        else if (err?.code === 2) setGeoError("Position indisponible pour le moment. Réessayez.");
        else setGeoError("Impossible d'obtenir votre position (délai dépassé).");
      },
      { enableHighAccuracy: true, timeout: 10000 },
    );
  };

  const onChangeRadius = (idx) => {
    setRadiusIdx(idx);
    const activeCoords = coords || (geo?.active ? { lat: geo.lat, lng: geo.lng } : null);
    if (activeCoords) applyGeoQuery(activeCoords, RADIUS_STEPS[idx].value, false);
  };

  const resetGeo = () => {
    clearTimeout(debounceRef.current);
    setCoords(null);
    setGeoError("");
    setSelected(null);
    applyGeoQuery(null, null, true);
  };

  const urgent = items.filter((a) => a.urgent);
  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter(
      (a) =>
        (!kind || (kind === "urgent" ? a.urgent : !a.urgent)) &&
        (!status || (a.urgent && a.status === status)) &&
        (!animal || a.animal === animal) &&
        (!mineOnly || a.mine) &&
        (!q || a.title.toLowerCase().includes(q) || (a.address || "").toLowerCase().includes(q)),
    );
  }, [items, kind, status, animal, mineOnly, query]);
  const sel = shown.find((a) => a.id === selected) || null;
  const mineCount = items.filter((a) => a.mine).length;

  const tiles = [
    ["urgent", "ouvert", urgent.filter((a) => ["ouvert", "sans_partenaire"].includes(a.status)).length, "en attente d'aide", REPORT_COLORS.ouvert],
    ["urgent", "en_cours", urgent.filter((a) => ["en_cours", "en_soins"].includes(a.status)).length, "pris en charge", REPORT_COLORS.en_cours],
    ["urgent", "resolu", urgent.filter((a) => a.status === "resolu").length, "aidés", "#c8f169"],
    ["observation", "", items.length - urgent.length, "observations", "#9cc6ec"],
  ];

  return (
    <>
      <Head title="Animaux" />
      <PageHeader eyebrow="Services citoyens" title="Animaux" subtitle="Un animal blessé, errant ou en danger ? Placez-le sur la carte, un partenaire de la ville intervient. Vous pouvez aussi partager un animal observé." icon={PawPrint}>
        {badges_summary && (
          <Link href={urls.dashboard} className="inline-flex items-center gap-2 rounded-full border border-green/25 bg-mint px-4 py-2 text-xs font-semibold text-green transition hover:bg-lime hover:text-deep">
            <Award className="size-4" />
            {badges_summary.main_badge
              ? `${badges_summary.main_badge.name} · ${badges_summary.main_badge.level_label}`
              : "Mes badges"}
            <span className="rounded-full bg-paper px-2 py-0.5 text-[11px] font-bold text-ink">{badges_summary.points} pts</span>
          </Link>
        )}
        {create_url && (
          <Btn href={create_url} icon={Plus} size="lg">
            Signaler un animal
          </Btn>
        )}
        {manage_url && (
          <Btn href={manage_url} icon={ShieldCheck} size="lg">
            Tableau de gestion
          </Btn>
        )}
      </PageHeader>

      {/* Chiffres */}
      <div className="grain relative mb-6 grid grid-cols-2 gap-px overflow-hidden rounded-[1.75rem] bg-deep text-paper sm:grid-cols-4">
        {tiles.map(([k, s, n, label, color]) => {
          const on = kind === k && status === s;
          return (
            <button key={label} type="button" onClick={() => (on ? (setKind(""), setStatus("")) : (setKind(k), setStatus(s)))} className={cn("relative cursor-pointer px-5 py-4 text-left transition hover:bg-white/5", on && "bg-white/10")}>
              <p className="font-serif text-4xl leading-none font-medium" style={{ color }}>
                {n}
              </p>
              <p className="mt-1.5 text-sm text-paper/60">{label}</p>
            </button>
          );
        })}
      </div>

      {items.length === 0 && !geo?.active ? (
        <EmptyState icon={PawPrint} title="Aucun animal signalé pour le moment." text="Un animal en difficulté ou une belle rencontre ? Partagez-le.">
          {create_url && (
            <Btn href={create_url} icon={Plus}>
              Signaler un animal
            </Btn>
          )}
        </EmptyState>
      ) : (
        <>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <Chips
              options={[
                { value: "", label: "Tout", count: items.length },
                { value: "urgent", label: "En difficulté", icon: Siren, count: urgent.length },
                { value: "observation", label: "Observations", icon: Binoculars, count: items.length - urgent.length },
              ]}
              value={kind}
              onChange={(v) => (setKind(v), setStatus(""))}
            />
            <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
              <button
                type="button"
                onClick={locateMe}
                disabled={locating}
                className={cn(
                  "inline-flex cursor-pointer items-center gap-2 rounded-full border px-4 py-2.5 text-sm font-semibold transition disabled:opacity-60",
                  geo?.active ? "border-deep bg-deep text-lime" : "border-green/35 bg-mint text-green hover:bg-green hover:text-paper",
                )}
              >
                {locating ? <LoaderCircle className="size-4 animate-spin" /> : <LocateFixed className="size-4" />}
                Autour de moi
              </button>
              <label className="relative min-w-0 flex-1 sm:w-64 sm:flex-initial">
                <Search className="pointer-events-none absolute top-1/2 left-4 size-4 -translate-y-1/2 text-muted" />
                <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Espèce ou lieu…" aria-label="Rechercher" className="w-full rounded-full border border-line bg-paper py-2.5 pr-4 pl-11 text-sm outline-none transition focus:border-green focus:ring-4 focus:ring-green/10" />
              </label>
            </div>
          </div>

          {geoError && (
            <p role="alert" className="mb-3 flex items-center gap-2 rounded-2xl border border-coral/40 bg-coral/10 px-4 py-2.5 text-sm font-medium text-[#b4532f]">
              <AlertCircle className="size-4 shrink-0" /> {geoError}
            </p>
          )}

          {(geo?.active || coords) && (
            <div className="mb-4 flex flex-wrap items-center justify-between gap-4 rounded-[1.5rem] border border-green/25 bg-mint/55 px-4 py-3">
              <div className="flex flex-wrap items-center gap-3">
                <span className="flex items-center gap-1.5 text-sm font-semibold text-deep">
                  <MapPin className="size-4 text-green" /> Rayon : <span className="text-green">{RADIUS_STEPS[radiusIdx].label}</span>
                </span>
                <input
                  type="range"
                  min={0}
                  max={RADIUS_STEPS.length - 1}
                  step={1}
                  value={radiusIdx}
                  onChange={(e) => onChangeRadius(Number(e.target.value))}
                  aria-label="Rayon de recherche autour de moi"
                  className="w-32 accent-[#087a5b] cursor-pointer sm:w-40"
                />
                <div className="flex flex-wrap items-center gap-1.5">
                  {RADIUS_STEPS.map((step, idx) => (
                    <button
                      key={step.label}
                      type="button"
                      onClick={() => onChangeRadius(idx)}
                      className={cn(
                        "cursor-pointer rounded-full border px-3 py-1 text-xs font-semibold transition",
                        radiusIdx === idx ? "border-deep bg-deep text-lime" : "border-line bg-paper text-ink hover:border-green",
                      )}
                    >
                      {step.label}
                    </button>
                  ))}
                </div>
              </div>
              <button
                type="button"
                onClick={resetGeo}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-line bg-paper px-3.5 py-1.5 text-xs font-semibold text-ink transition hover:border-ink/30"
              >
                <RotateCcw className="size-3.5" /> Réinitialiser
              </button>
            </div>
          )}
          <div className="mb-6 flex flex-wrap items-center gap-2">
            <Chips options={[{ value: "", label: "Tous les animaux" }, ...animals.map((a) => ({ ...a, icon: ANIMAL_ICONS[a.value] }))]} value={animal} onChange={setAnimal} />
            {kind === "urgent" && (
              <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filtrer par statut" className="cursor-pointer rounded-full border border-line bg-paper px-4 py-2 text-sm">
                <option value="">Tous les statuts</option>
                {statuses.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
            )}
            {auth.user && mineCount > 0 && (
              <button type="button" onClick={() => setMineOnly((v) => !v)} className={cn("cursor-pointer rounded-full border px-4 py-2 text-sm font-medium transition", mineOnly ? "border-lime bg-lime text-deep" : "border-line bg-paper hover:border-ink/30")}>
                Mes signalements ({mineCount})
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[1.25fr_1fr]">
            <div className="lg:sticky lg:top-6">
              <div className="relative overflow-hidden rounded-[1.75rem] border border-line bg-paper p-2">
                <Suspense fallback={<div className="h-[22rem] animate-pulse rounded-[1.4rem] bg-pale sm:h-[34rem]" />}>
                  <ReportMap
                    reports={shown}
                    selectedId={selected}
                    onSelect={setSelected}
                    userLocation={geo?.active ? { lat: geo.lat, lng: geo.lng, radius: geo.rayon } : null}
                    iconFor={iconFor}
                    colorFor={animalColor}
                    label="Carte des animaux"
                    className="h-[22rem] rounded-[1.4rem] sm:h-[34rem]"
                  />
                </Suspense>
                {sel && (
                  <div className="absolute inset-x-5 bottom-5 z-[500] flex items-center gap-3 rounded-2xl bg-paper/95 p-3 shadow-xl backdrop-blur">
                    <span className="grid size-11 shrink-0 place-items-center rounded-xl text-paper" style={{ background: animalColor(sel) }}>
                      {(() => {
                        const I = iconFor(sel);
                        return <I className="size-5" />;
                      })()}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-semibold">{sel.title}</p>
                      <p className="truncate text-xs text-muted">
                        {sel.case_label}
                        {sel.urgent && ` · ${sel.status_label}`}
                        {sel.distance_m != null && ` · ${fmtDistance(sel.distance_m)}`}
                        {sel.volunteer_count > 0 && ` · ${sel.volunteer_count} volontaire${sel.volunteer_count > 1 ? "s" : ""} en route`}
                      </p>
                    </div>
                    <Btn href={sel.url} size="sm" arrow>
                      Voir
                    </Btn>
                    <button type="button" aria-label="Fermer" onClick={() => setSelected(null)} className="grid size-8 cursor-pointer place-items-center rounded-full text-muted hover:bg-mint">
                      <X className="size-4" />
                    </button>
                  </div>
                )}
              </div>
              <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 px-2 text-xs text-muted">
                <span className="flex items-center gap-1.5">
                  <i className="size-2.5 rounded-full" style={{ background: REPORT_COLORS.ouvert }} /> en attente d'aide
                </span>
                <span className="flex items-center gap-1.5">
                  <i className="size-2.5 rounded-full" style={{ background: REPORT_COLORS.en_cours }} /> pris en charge
                </span>
                <span className="flex items-center gap-1.5">
                  <i className="size-2.5 rounded-full" style={{ background: REPORT_COLORS.resolu }} /> aidé
                </span>
                <span className="flex items-center gap-1.5">
                  <i className="size-2.5 rounded-full" style={{ background: OBSERVATION_COLOR }} /> observation
                </span>
              </p>
            </div>

            <div className="flex flex-col gap-3">
              <p className="px-1 text-sm text-muted">
                {shown.length} résultat{shown.length > 1 ? "s" : ""}
              </p>
              {shown.length === 0 ? (
                geo?.active && geo.rayon != null ? (
                  <EmptyState
                    icon={MapPin}
                    title={`Aucun animal dans un rayon de ${fmtRadius(geo.rayon)}`}
                    text="Élargissez la zone ou réinitialisez les filtres."
                  >
                    <div className="flex flex-wrap items-center justify-center gap-2">
                      {radiusIdx < RADIUS_STEPS.length - 1 && (
                        <Btn onClick={() => onChangeRadius(radiusIdx + 1)}>
                          Élargir à {RADIUS_STEPS[radiusIdx + 1].label}
                        </Btn>
                      )}
                      <Btn variant="ghost" onClick={() => (setKind(""), setStatus(""), setAnimal(""), setMineOnly(false), setQuery(""), resetGeo())}>
                        Réinitialiser
                      </Btn>
                    </div>
                  </EmptyState>
                ) : (
                  <EmptyState icon={Search} title="Aucun résultat" text="Essayez un autre filtre.">
                    <Btn variant="ghost" onClick={() => (setKind(""), setStatus(""), setAnimal(""), setMineOnly(false), setQuery(""))}>
                      Tout afficher
                    </Btn>
                  </EmptyState>
                )
              ) : (
                shown.map((a) => <Card key={a.id} a={a} selected={a.id === selected} onSelect={setSelected} />)
              )}
            </div>
          </div>
        </>
      )}
    </>
  );
}

AnimalList.layout = appLayout;
