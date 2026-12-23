// Nouvelles stations (IA, sprint 3) : où ouvrir les prochaines stations ? Des lieux réels qui attirent du monde
// (OpenStreetMap), notés sur 100 selon les critères du document « emplacements » de la ville et les trajets des 90 derniers
// jours. Le calcul est dans mobilite/ia/emplacements.py ; l'IA reprend les meilleurs dans le rapport du bilan écologique.
import { useMemo, useState } from "react";
import { Head } from "@inertiajs/react";
import { motion } from "motion/react";
import { ArrowLeft, Bike, Building2, Info, Landmark, Leaf, MapPinPlus, Plus, Route, Sparkles, Users } from "lucide-react";
import { Tile } from "../../components/IaKit";
import StationMap from "../../components/StationMap";
import { adminLayout } from "../../layouts/AppShell";
import { Badge, Btn, Card, EmptyState, PageHeader, STATION_ICONS, cn, ease } from "../../lib/ui";

const nb = (x, d = 1) => (Number.isInteger(x) ? String(x) : x.toFixed(d).replace(/\.?0+$/, "").replace(".", ","));
const distance = (km) => (km < 1 ? `${Math.round((km * 1000) / 10) * 10} m` : `${nb(km)} km`);

const CRITERES = {
  axe: { label: "Axe fréquenté", icon: Route },
  secteur: { label: "Demande du secteur", icon: Bike },
  couverture: { label: "Couverture", icon: MapPinPlus },
  lieu: { label: "Lieu attractif", icon: Landmark },
  habitants: { label: "Habitants", icon: Users },
};

/** Note sur 100, en anneau. */
function ScoreRing({ score }) {
  const r = 26;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative size-16 shrink-0" title="Note sur 100 selon les critères de la ville">
      <svg viewBox="0 0 64 64" className="size-full -rotate-90" aria-hidden>
        <circle cx="32" cy="32" r={r} fill="none" stroke="currentColor" strokeWidth="7" className="text-ink/[0.07]" />
        <motion.circle cx="32" cy="32" r={r} fill="none" stroke="#087a5b" strokeWidth="7" strokeLinecap="round" strokeDasharray={c} initial={{ strokeDashoffset: c }} animate={{ strokeDashoffset: c * (1 - score / 100) }} transition={{ duration: 0.9, ease }} />
      </svg>
      <span className="absolute inset-0 grid place-items-center leading-none">
        <b className="text-base tabular-nums">{score}</b>
        <span className="sr-only">sur 100</span>
      </span>
    </div>
  );
}

function Critere({ c }) {
  const def = CRITERES[c.cle];
  const Icon = def.icon;
  return (
    <li className="grid grid-cols-[1.1rem_8.5rem_1fr_3.2rem] items-center gap-2 text-xs">
      <Icon className="size-3.5 text-muted" />
      <span className="truncate text-ink/75">{def.label}</span>
      <span className="h-1.5 overflow-hidden rounded-full bg-ink/[0.06]">
        <motion.span className="block h-full rounded-full bg-green" initial={{ width: 0 }} animate={{ width: `${(c.points / c.max) * 100}%` }} transition={{ duration: 0.7, ease }} />
      </span>
      <span className="text-right font-semibold tabular-nums">
        {nb(c.points, 0)}
        <span className="font-normal text-muted">/{c.max}</span>
      </span>
    </li>
  );
}

function Recommandation({ r, active, onFocus }) {
  return (
    <motion.li
      id={`lieu-${r.id}`}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease, delay: r.rang * 0.05 }}
      className={cn("scroll-mt-6 rounded-[1.4rem] border bg-paper p-4 transition-shadow sm:p-5", active ? "border-deep/30 shadow-[0_14px_36px_#15362e14]" : "border-line")}
    >
      <div className="flex items-start gap-3.5">
        <span className="grid size-9 shrink-0 place-items-center rounded-full bg-deep font-serif text-lg text-lime">{r.rang}</span>
        <div className="min-w-0 flex-1">
          <b className="block text-[15px] leading-snug">{r.nom}</b>
          <div className="mt-1 flex flex-wrap items-center gap-1.5">
            <Badge tone="green">{r.categorie_label}</Badge>
            <span className="text-xs text-muted">
              à {distance(r.station_proche.km)} de {r.station_proche.name}
            </span>
          </div>
        </div>
        <ScoreRing score={r.score} />
      </div>

      <dl className="mt-4 grid grid-cols-1 gap-2 text-sm sm:grid-cols-2">
        <div className="rounded-xl bg-pale/70 px-3 py-2">
          <dt className="text-[11px] text-muted">Trajets concernés</dt>
          <dd className="font-semibold">{r.trajets_texte}</dd>
        </div>
        <div className="rounded-xl bg-pale/70 px-3 py-2">
          <dt className="text-[11px] text-muted">Premier stock conseillé</dt>
          <dd className="flex flex-wrap items-center gap-x-2 font-semibold">
            {r.stock.map((s) => {
              const Icon = STATION_ICONS[s.type] || Bike;
              return (
                <span key={s.type} className="inline-flex items-center gap-1">
                  <Icon className="size-3.5 text-green" /> {s.nombre}
                </span>
              );
            })}
            <span className="font-normal text-muted">· {r.stock_texte}</span>
          </dd>
        </div>
      </dl>

      <ul className="mt-4 space-y-1.5">
        {r.criteres.map((c) => (
          <Critere key={c.cle} c={c} />
        ))}
      </ul>

      <ul className="mt-4 space-y-1 rounded-xl bg-ink/[0.035] px-3 py-2.5 text-[13px] leading-snug text-ink/75">
        {r.raisons.map((x) => (
          <li key={x.texte} className="flex gap-2">
            <Sparkles className="mt-0.5 size-3.5 shrink-0 text-green" /> {x.texte}
          </li>
        ))}
      </ul>

      <div className="mt-4 flex flex-wrap items-center justify-end gap-2">
        <Btn size="sm" variant="ghost" icon={MapPinPlus} onClick={() => onFocus(r)}>
          Voir sur la carte
        </Btn>
        <Btn size="sm" href={r.creer_url} icon={Plus}>
          Créer cette station
        </Btn>
      </div>
    </motion.li>
  );
}

export default function Emplacements({ analyse, urls }) {
  const { recommandations, axes, regles } = analyse;
  // Cadrage de départ : les emplacements conseillés et leurs stations voisines (les stations lointaines restent à un dézoom).
  const [focus, setFocus] = useState(() => {
    const proches = new Set(recommandations.map((r) => r.station_proche.id));
    const pts = [...recommandations.map((r) => [r.lat, r.lng]), ...analyse.stations.filter((s) => proches.has(s.id)).map((s) => [s.lat, s.lng])];
    return pts.length > 1 ? pts : null;
  });
  const [active, setActive] = useState(null);

  const stations = useMemo(
    () => [
      ...analyse.stations.map((s) => ({ ...s, pin: { kind: "calm", badge: s.trajets } })),
      ...recommandations.map((r) => ({ id: r.id, name: r.nom.length > 28 ? `${r.nom.slice(0, 27)}…` : r.nom, lat: r.lat, lng: r.lng, pin: { kind: "new", badge: r.rang } })),
    ],
    [analyse],
  );
  const flows = useMemo(() => axes.map((a) => ({ from: [a.a.lat, a.a.lng], to: [a.b.lat, a.b.lng], count: a.trajets, label: `${a.a.name} ↔ ${a.b.name}` })), [analyse]);
  const show = (r) => {
    setActive(r.id);
    setFocus([[r.lat, r.lng]]);
    document.getElementById("carte")?.scrollIntoView({ behavior: "smooth", block: "center" });
  };
  const pick = (id) => {
    const r = recommandations.find((x) => x.id === id);
    if (!r) return;
    setActive(r.id);
    document.getElementById(`lieu-${r.id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  return (
    <>
      <Head title="Nouvelles stations" />
      <PageHeader
        eyebrow="Gestion · IA"
        title="Nouvelles stations"
        subtitle="Où ouvrir les prochaines stations ? Des lieux réels qui attirent du monde (gares, universités, plages…), notés selon les critères de la ville et les trajets des 90 derniers jours."
        icon={MapPinPlus}
      >
        <Btn href={urls.bilan} variant="ghost" icon={Leaf}>
          Bilan écologique
        </Btn>
        <Btn href={urls.back} variant="ghost" icon={ArrowLeft}>
          Mobilité
        </Btn>
      </PageHeader>

      {!analyse.disponible ? (
        <EmptyState icon={MapPinPlus} title="Les lieux ne sont pas encore importés" text="Lancez « python manage.py importer_lieux » : la ville récupère une fois les gares, universités, plages… autour des stations, depuis OpenStreetMap." />
      ) : (
        <>
          <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Tile dark icon={MapPinPlus} value={recommandations.length} label={recommandations.length > 1 ? "emplacements conseillés" : "emplacement conseillé"} sub={`à plus de ${nb(regles.espacement_km)} km les uns des autres`} />
            <Tile icon={Building2} value={analyse.lieux_etudies} label="lieux étudiés" sub={`${analyse.exclus} écartés : à moins de ${regles.min_m} m d'une station`} />
            <Tile icon={Route} value={axes.length} label={axes.length > 1 ? "axes de plus de 3 km" : "axe de plus de 3 km"} sub={`avec des trajets sur ${analyse.fenetre_jours} jours`} />
            <Tile icon={Bike} value={regles.taille} label="véhicules par station" sub="taille médiane d'une station du réseau" />
          </div>

          <div className="mb-6 grid grid-cols-1 items-start gap-5 xl:grid-cols-[1.15fr_1fr]">
            <Card id="carte" className="overflow-hidden p-2 xl:sticky xl:top-6">
              <StationMap stations={stations} flows={flows} focus={focus} onPick={pick} className="h-[22rem] rounded-[1.4rem] sm:h-[30rem] xl:h-[38rem]" />
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 px-4 py-3 text-xs text-muted">
                <span className="flex items-center gap-1.5">
                  <i className="grid size-4 place-items-center rounded-full bg-green text-[9px] font-bold text-paper ring-2 ring-lime">1</i> Emplacement conseillé
                </span>
                <span className="flex items-center gap-1.5">
                  <i className="size-3 rounded-full border-2 border-[#b8c4bf] bg-paper" /> Station existante (trajets sur 90 j)
                </span>
                <span className="flex items-center gap-1.5">
                  <i className="h-1 w-5 rounded-full bg-green/75" /> Axe fréquenté
                </span>
                <span className="ml-auto">Lieux : © les contributeurs d'OpenStreetMap</span>
              </div>
            </Card>

            <div className="min-w-0">
              {recommandations.length === 0 ? (
                <EmptyState icon={MapPinPlus} title="Aucun emplacement à proposer" text="Tous les lieux étudiés sont déjà à moins de 500 m d'une station." />
              ) : (
                <ul className="flex flex-col gap-4">
                  {recommandations.map((r) => (
                    <Recommandation key={r.id} r={r} active={active === r.id} onFocus={show} />
                  ))}
                </ul>
              )}
            </div>
          </div>

          <details className="group rounded-[1.75rem] border border-line bg-paper p-6">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-3 font-serif text-2xl">
              <span className="flex items-center gap-2.5">
                <Info className="size-5 text-green" /> Comment les emplacements sont notés
              </span>
              <Plus className="size-5 text-muted transition group-open:rotate-45" />
            </summary>
            <ol className="mt-4 space-y-3 text-sm leading-relaxed text-ink/75">
              <li>
                <b className="text-ink">Les candidats.</b> Des lieux réels qui attirent du monde, à moins de 4 km d'une station : {Object.values(regles.categories).join(", ").toLowerCase()}. Un lieu à moins de{" "}
                {regles.min_m} m d'une station est écarté : les deux stations se feraient concurrence.
              </li>
              <li>
                <b className="text-ink">Axe fréquenté ({regles.points.axe} pts).</b> Le lieu est sur le chemin entre deux stations éloignées de plus de {regles.axe_min_km} km : une station intermédiaire raccourcit
                la marche de ceux qui habitent ou travaillent entre les deux. Points selon le nombre de trajets de l'axe.
              </li>
              <li>
                <b className="text-ink">Demande du secteur ({regles.points.secteur} pts).</b> Trajets partis ou arrivés aux stations à moins de {nb(regles.secteur_km)} km, les plus proches comptant davantage.
              </li>
              <li>
                <b className="text-ink">Couverture ({regles.points.couverture} pts).</b> Une zone est bien couverte à moins de {regles.couvert_m} m d'une station (10 minutes à pied), mal desservie au-delà de{" "}
                {nb(regles.mal_desservi_km)} km.
              </li>
              <li>
                <b className="text-ink">Lieu ({regles.points.lieu} pts) et habitants ({regles.points.habitants} pts).</b> Gare 15, université 13, hôpital 12, commerce 11, plage 10, site touristique 9 ; habitants
                inscrits qui suivent le quartier du lieu.
              </li>
              <li>
                <b className="text-ink">Le premier stock.</b> La taille médiane d'une station du réseau ({regles.taille} véhicules), répartie selon les véhicules utilisés sur l'axe ou dans le secteur. Le bus
                suit ses lignes : il n'est pas proposé.
              </li>
            </ol>
          </details>
        </>
      )}
    </>
  );
}

Emplacements.layout = adminLayout;
