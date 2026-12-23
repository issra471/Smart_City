// Maintenance prédictive (IA, sprint 3) : quels véhicules réviser cette semaine, avant qu'ils tombent en panne
// pendant le trajet d'un citoyen. Le calcul est dans mobilite/ia/maintenance.py ; l'IA rédige l'ordre de travail.
import { useMemo, useState } from "react";
import { Head, router } from "@inertiajs/react";
import { AnimatePresence, motion } from "motion/react";
import { Activity, AlertTriangle, ArrowLeft, Bike, Check, CircleCheck, ClipboardList, Info, LoaderCircle, Package, Plus, ShieldCheck, Sparkles, Undo2, Wrench } from "lucide-react";
import { GroupedBars } from "../../components/Charts";
import { RedactionIA, Stepper, Tile } from "../../components/IaKit";
import PanneList from "../../components/PanneList";
import StationMap from "../../components/StationMap";
import { adminLayout } from "../../layouts/AppShell";
import { Badge, Btn, Card, PageHeader, STATION_ICONS, cn, ease, fmtRelative } from "../../lib/ui";

const NOMS = { velo: ["vélo", "vélos"], trottinette: ["trottinette", "trottinettes"], scooter: ["scooter", "scooters"] };
const FEM = new Set(["trottinette"]);
const veh = (type, n) => `${n} ${NOMS[type]?.[n > 1 ? 1 : 0] ?? type}`;
const nb = (x, d = 1) => (Number.isInteger(x) ? String(x) : x.toFixed(d).replace(/\.?0+$/, "").replace(".", ","));
const pct = (x) => `${Math.round(x * 100)} %`;

const NIVEAU = {
  eleve: { label: "Risque élevé", tone: "coral", color: "#e0603a", pin: "empty", soft: "bg-coral/15 text-[#b4532f]" },
  moyen: { label: "Risque moyen", tone: "amber", color: "#d99a16", pin: "low", soft: "bg-[#f4c95d]/30 text-[#7a5a10]" },
  faible: { label: "Risque faible", tone: "green", color: "#087a5b", pin: "calm", soft: "bg-mint text-green" },
};

/** Anneau de risque : la part colorée est la probabilité d'au moins une panne dans la semaine. */
function RiskRing({ risk, level, size = 64 }) {
  const r = 26;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} title="Probabilité d'au moins une panne dans les 7 prochains jours">
      <svg viewBox="0 0 64 64" className="size-full -rotate-90" aria-hidden>
        <circle cx="32" cy="32" r={r} fill="none" stroke="currentColor" strokeWidth="7" className="text-ink/[0.07]" />
        <motion.circle
          cx="32"
          cy="32"
          r={r}
          fill="none"
          stroke={NIVEAU[level].color}
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={c}
          initial={{ strokeDashoffset: c }}
          animate={{ strokeDashoffset: c * (1 - Math.max(0.02, risk)) }}
          transition={{ duration: 0.9, ease }}
        />
      </svg>
      <span className="absolute inset-0 grid place-items-center text-sm font-bold tabular-nums">{Math.round(risk * 100)}%</span>
    </div>
  );
}

/** Une ligne à réviser (une station × un type) : risque, problèmes probables, pourquoi, et « Révision faite ». */
function RiskCard({ x, onDone, busy }) {
  const [bad, setBad] = useState(0);
  const Icon = STATION_ICONS[x.type] || Bike;
  const n = NIVEAU[x.niveau];
  return (
    <motion.li id={`risk-${x.id}`} layout initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35, ease }} className="scroll-mt-6 rounded-[1.4rem] border border-line bg-paper p-4">
      <div className="flex items-start gap-3.5">
        <RiskRing risk={x.risque} level={x.niveau} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <b className="text-[15px]">{x.station.name}</b>
            <Badge tone={n.tone} dot>
              {n.label}
            </Badge>
          </div>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-sm text-muted">
            <Icon className="size-4" /> {veh(x.type, x.flotte)} à contrôler
            {x.maintenance > 0 && <span className="text-[#9a6c0c]">· {x.maintenance} déjà en réparation</span>}
          </p>
          <p className="mt-1 text-xs text-muted">≈ {nb(x.pannes_prevues, 2)} panne{x.pannes_prevues >= 2 ? "s" : ""} attendue{x.pannes_prevues >= 2 ? "s" : ""} sur 7 jours</p>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap gap-1.5">
        <span className="text-xs font-semibold text-muted">À contrôler d'abord :</span>
        {x.problemes.map((p) => (
          <span key={p.code} className="rounded-full bg-ink/[0.045] px-2.5 py-0.5 text-[12px] font-semibold">
            {p.label} <span className="font-normal text-muted">{pct(p.part)}</span>
          </span>
        ))}
      </div>

      <ul className="mt-3 space-y-1 rounded-xl bg-ink/[0.035] px-3 py-2.5 text-[13px] leading-snug text-ink/75">
        {x.raisons.map((r) => (
          <li key={r} className="flex gap-2">
            <Sparkles className="mt-0.5 size-3.5 shrink-0 text-green" /> {r}
          </li>
        ))}
      </ul>

      {x.revision ? (
        <p className="mt-3 flex items-center gap-2 rounded-xl bg-mint px-3 py-2 text-[13px] font-semibold text-green">
          <ShieldCheck className="size-4" /> Révisée {fmtRelative(x.revision.date)}
          {x.revision.par && ` par ${x.revision.par}`}
          {x.revision.trouves > 0 && ` · ${x.revision.trouves} mis en réparation`}
        </p>
      ) : (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Stepper value={bad} min={0} max={x.disponibles} onChange={setBad} less="Un de moins en mauvais état" more="Un de plus en mauvais état" />
            <span className="text-xs leading-tight text-muted">
              en mauvais état
              <br />
              <span className="text-muted/80">{bad > 0 ? "passeront en réparation" : "aucun pour l'instant"}</span>
            </span>
          </div>
          <Btn size="sm" icon={busy ? LoaderCircle : Check} onClick={() => onDone(x, bad)} disabled={busy} className={busy ? "[&_svg]:animate-spin" : ""}>
            Révision faite
          </Btn>
        </div>
      )}
    </motion.li>
  );
}

/** Toutes les lignes du parc, de la plus à risque à la moins à risque. */
function RiskTable({ lignes, onPick }) {
  const max = Math.max(0.05, ...lignes.map((x) => x.risque));
  return (
    <ul className="divide-y divide-line/70">
      {lignes.map((x) => {
        const Icon = STATION_ICONS[x.type] || Bike;
        const n = NIVEAU[x.niveau];
        return (
          <li key={x.id} id={`row-${x.id}`} className="scroll-mt-6">
            <button type="button" onClick={() => onPick(x)} className="grid w-full cursor-pointer grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 py-2.5 text-left transition hover:bg-pale/50 sm:grid-cols-[13rem_1fr_6rem_7rem]">
              <span className="flex min-w-0 items-center gap-2 text-sm font-semibold">
                <Icon className="size-4 shrink-0 text-muted" />
                <span className="truncate">
                  {x.station.name} <span className="font-normal text-muted">· {x.type_label}</span>
                </span>
              </span>
              <span className="order-last col-span-2 h-2 overflow-hidden rounded-full bg-ink/5 sm:order-none sm:col-span-1">
                <span className="block h-full rounded-full" style={{ width: `${Math.max(2, (x.risque / max) * 100)}%`, background: n.color }} />
              </span>
              <span className="text-right text-sm font-bold tabular-nums" style={{ color: n.color }}>
                {pct(x.risque)}
              </span>
              <span className="hidden text-right text-xs text-muted tabular-nums sm:block">{nb(x.km, 0)} km prévus</span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function Controle({ c }) {
  if (!c) return null;
  const qualite = c.auc >= 0.7 ? "bon" : c.auc >= 0.6 ? "utile mais encore imprécis" : "encore faible";
  const data = c.serie.map((s) => {
    const [, m, d] = s.semaine.split("-");
    return { label: `${d}/${m}`, prevues: Math.round(s.prevues * 10) / 10, observees: s.observees };
  });
  return (
    <Card className="overflow-hidden p-6">
      <h2 className="flex items-center gap-2.5 font-serif text-2xl">
        <Activity className="size-5 text-green" /> Le modèle sur le passé
      </h2>
      <p className="mt-0.5 mb-5 text-sm text-muted">Chaque semaine, la prévision refaite avec les seules données d'avant, comparée aux pannes signalées ensuite.</p>
      <GroupedBars
        data={data}
        height="h-36"
        gap="gap-1 sm:gap-2"
        showLabel={(i) => (data.length - 1 - i) % 2 === 0}
        ariaLabel="Pannes prévues et pannes signalées, semaine par semaine"
        series={[
          { key: "prevues", label: "Prévues", color: "#9fd8b9" },
          { key: "observees", label: "Signalées", color: "#0b2a23" },
        ]}
      />
      <dl className="mt-5 grid grid-cols-1 gap-3 text-sm sm:grid-cols-3">
        <div className="rounded-2xl bg-pale/70 p-3.5">
          <dt className="text-xs text-muted">Volume</dt>
          <dd className="mt-0.5">
            <b className="font-serif text-2xl">{nb(c.prevues)}</b> prévues pour <b className="font-serif text-2xl">{c.observees}</b> signalées
          </dd>
        </div>
        <div className="rounded-2xl bg-pale/70 p-3.5">
          <dt className="text-xs text-muted">Tiers le plus à risque</dt>
          <dd className="mt-0.5">
            <b className="font-serif text-2xl">{pct(c.tiers)}</b> des pannes <span className="text-muted">(33 % au hasard)</span>
          </dd>
        </div>
        <div className="rounded-2xl bg-pale/70 p-3.5">
          <dt className="text-xs text-muted">Pouvoir de tri (AUC)</dt>
          <dd className="mt-0.5">
            <b className="font-serif text-2xl">{nb(c.auc, 2)}</b> <span className="text-muted">{qualite}</span>
          </dd>
        </div>
      </dl>
      <p className="mt-3 text-xs text-muted">
        Sur {c.semaines} semaines. Le volume de pannes est bien prévu ; pour dire <i>où</i> elles arriveront, il y a encore peu de pannes dans l'historique : le modèle s'affine avec chacune.
      </p>
    </Card>
  );
}

function Historique({ history }) {
  const [undoing, setUndoing] = useState(null);
  if (!history.length) return null;
  return (
    <Card className="p-6">
      <h2 className="font-serif text-2xl">Révisions récentes</h2>
      <p className="mt-0.5 mb-4 text-sm text-muted">Les 14 derniers jours. Une erreur ? Annulez dans les 2 heures : les véhicules mis en réparation redeviennent disponibles.</p>
      <ul className="divide-y divide-line/70">
        {history.map((h) => {
          const Icon = STATION_ICONS[h.type] || Bike;
          return (
            <li key={h.id} className="flex flex-wrap items-center gap-3 py-3">
              <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-mint text-green">
                <Icon className="size-4" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold">
                  {h.station} · {veh(h.type, h.vehicules)} contrôlé{FEM.has(h.type) ? "e" : ""}
                  {h.vehicules > 1 ? "s" : ""}
                  {h.en_reparation > 0 && <span className="text-[#9a6c0c]"> · {h.en_reparation} en réparation</span>}
                </p>
                <p className="text-xs text-muted">
                  {fmtRelative(h.date)}
                  {h.by && ` · par ${h.by}`}
                </p>
              </div>
              {h.undo_url && (
                <Btn
                  size="sm"
                  variant="ghost"
                  icon={undoing === h.id ? LoaderCircle : Undo2}
                  disabled={undoing != null}
                  onClick={() => router.post(h.undo_url, {}, { forceFormData: true, preserveScroll: true, onStart: () => setUndoing(h.id), onFinish: () => setUndoing(null) })}
                >
                  Annuler
                </Btn>
              )}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}

export default function Maintenance({ plan, controle, evitees, pannes, history, urls }) {
  const { resume, regles } = plan;
  const [busy, setBusy] = useState(null);
  const [focus, setFocus] = useState(null);
  const [showAll, setShowAll] = useState(false);

  const done = (x, bad) =>
    router.post(
      urls.faire,
      { station: x.station.id, type: x.type, en_reparation: bad, risque: x.risque },
      { forceFormData: true, preserveScroll: true, onStart: () => setBusy(x.id), onFinish: () => setBusy(null) },
    );

  const aReviser = plan.lignes.filter((x) => x.niveau !== "faible");
  const listed = aReviser.filter((x) => !x.revision).concat(aReviser.filter((x) => x.revision));

  // Carte : chaque station prend la couleur de son type le plus à risque ; la pastille affiche ce risque.
  const stations = useMemo(() => {
    const parStation = new Map();
    for (const x of plan.lignes) {
      const s = parStation.get(x.station.id);
      if (!s || x.risque > s.risque) parStation.set(x.station.id, { ...x.station, risque: x.risque, niveau: x.niveau });
    }
    return [...parStation.values()].map((s) => ({ ...s, pin: { kind: NIVEAU[s.niveau].pin, badge: `${Math.round(s.risque * 100)}%` } }));
  }, [plan]);
  // Clic sur une station de la carte : sa carte « à réviser » si elle en a une, sinon sa ligne dans « Tout le parc ».
  const pick = (id) => {
    const card = listed.find((x) => x.station.id === id);
    if (!card) setShowAll(true);
    const target = card ? `risk-${card.id}` : `row-${plan.lignes.find((x) => x.station.id === id)?.id}`;
    setTimeout(() => document.getElementById(target)?.scrollIntoView({ behavior: "smooth", block: "center" }), 50);
  };
  const showOnMap = (x) => {
    setFocus([[x.station.lat, x.station.lng]]);
    document.getElementById("carte")?.scrollIntoView({ behavior: "smooth", block: "center" });
  };
  const planKey = plan.lignes.map((x) => `${x.id}:${x.revision ? 1 : 0}`).join("|");

  return (
    <>
      <Head title="Maintenance prédictive" />
      <PageHeader
        eyebrow="Gestion · IA"
        title="Maintenance prédictive"
        subtitle="Le modèle estime, pour chaque station et chaque type de véhicule, le risque de panne des 7 prochains jours : révisez d'abord ceux-là, avant qu'un citoyen reste bloqué en route."
        icon={Wrench}
      >
        <Btn href={urls.back} variant="ghost" icon={ArrowLeft}>
          Mobilité
        </Btn>
      </PageHeader>

      {!plan.modele && (
        <p className="mb-6 flex items-start gap-2 rounded-[1.25rem] border border-[#d99a16]/40 bg-[#f4c95d]/15 px-4 py-3 text-sm text-[#7a5a10]">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" /> Le modèle de demande n'est pas encore disponible : l'usage de la semaine est estimé à partir des 4 dernières semaines.
        </p>
      )}

      {/* Chiffres clés */}
      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Tile dark icon={ClipboardList} value={resume.a_reviser} label={resume.a_reviser > 1 ? "lignes à réviser" : "ligne à réviser"} sub={`${resume.vehicules_a_reviser} véhicule${resume.vehicules_a_reviser > 1 ? "s" : ""} à contrôler`} />
        <Tile icon={Activity} value={`≈ ${nb(resume.pannes_prevues)}`} label="pannes attendues sur 7 jours" sub={`${pct(resume.risque_reseau)} de risque qu'au moins une survienne`} />
        <Tile icon={Wrench} value={resume.a_reparer} label={resume.a_reparer > 1 ? "pannes à réparer" : "panne à réparer"} sub="signalées par les citoyens" hot={resume.a_reparer > 0} />
        <Tile icon={ShieldCheck} value={evitees} label={evitees > 1 ? "pannes évitées" : "panne évitée"} sub="véhicules trouvés en mauvais état en révision (30 j)" />
      </div>

      <div className="mb-6 grid grid-cols-1 items-start gap-5 xl:grid-cols-[1.1fr_1fr]">
        <div className="flex min-w-0 flex-col gap-5 xl:sticky xl:top-6">
          <Card id="carte" className="overflow-hidden p-2">
            <StationMap stations={stations} focus={focus} onPick={pick} className="h-[20rem] rounded-[1.4rem] sm:h-[26rem]" />
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 px-4 py-3 text-xs text-muted">
              {Object.values(NIVEAU).map((n) => (
                <span key={n.label} className="flex items-center gap-1.5">
                  <i className="size-2.5 rounded-full" style={{ background: n.color }} /> {n.label}
                </span>
              ))}
              <span className="ml-auto">Pastille : risque du type le plus exposé de la station</span>
            </div>
          </Card>
          <RedactionIA
            url={urls.ordre}
            resetKey={planKey}
            empty={resume.a_reviser === 0 && plan.repetitions.length === 0}
            emptyLabel="Aucune révision urgente cette semaine"
            icon={ClipboardList}
            title="Ordre de travail"
            subtitle="La prévision est calculée ; l'IA en fait les consignes de l'équipe d'entretien, avec les fiches techniques."
            loading="L'IA prépare les révisions de la semaine…"
            iaNote="Rédigé par l'IA à partir de la prévision : vérifiez avant de partir."
            fallbackNote="IA indisponible : ordre de travail composé automatiquement à partir de la prévision."
          />
        </div>

        <div className="flex min-w-0 flex-col gap-5">
          <Card className="p-5 sm:p-6">
            <h2 className="flex items-center gap-2.5 font-serif text-2xl">
              À réviser cette semaine
              <span className="rounded-full bg-deep px-2 py-0.5 font-sans text-xs font-bold text-lime">{resume.a_reviser}</span>
            </h2>
            <p className="mt-0.5 mb-4 text-sm text-muted">
              Risque de panne d'au moins {regles.moyen} % sur 7 jours. Après la révision, indiquez combien de véhicules étaient en mauvais état : ils passent en réparation.
            </p>
            {listed.length === 0 ? (
              <div className="grid place-items-center rounded-[1.4rem] border border-dashed border-line bg-pale/50 px-6 py-10 text-center">
                <span className="mb-4 grid size-14 place-items-center rounded-full bg-mint text-green">
                  <CircleCheck className="size-7" />
                </span>
                <p className="font-serif text-xl">Rien d'urgent</p>
                <p className="mt-1.5 max-w-xs text-sm text-muted">Aucune ligne ne dépasse {regles.moyen} % de risque de panne cette semaine.</p>
              </div>
            ) : (
              <ul className="flex flex-col gap-3">
                <AnimatePresence initial={false}>
                  {listed.map((x) => (
                    <RiskCard key={x.id} x={x} onDone={done} busy={busy === x.id} />
                  ))}
                </AnimatePresence>
              </ul>
            )}
          </Card>

          {plan.repetitions.length > 0 && (
            <section className="rounded-[1.75rem] border border-coral/30 bg-coral/[0.07] p-5 sm:p-6">
              <h2 className="flex items-center gap-2.5 font-serif text-xl text-[#9c4325]">
                <AlertTriangle className="size-5" /> Pannes à répétition
              </h2>
              <p className="mt-0.5 text-sm text-[#9c4325]/80">Le même problème revient bien plus souvent que prévu : il y a sans doute une cause commune à chercher sur place.</p>
              <ul className="mt-3 space-y-3">
                {plan.repetitions.map((a) => (
                  <li key={`${a.station.id}-${a.type}-${a.probleme}`} className="rounded-2xl bg-paper/85 px-4 py-3 text-sm">
                    <p className="font-semibold">{a.texte}.</p>
                    <p className="mt-1 text-ink/70">{a.conseil}</p>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <Card className="p-5 sm:p-6">
            <h2 className="flex items-center gap-2.5 font-serif text-xl">
              <Package className="size-5 text-green" /> Pièces à prévoir cette semaine
            </h2>
            <p className="mt-0.5 mb-3 text-sm text-muted">De quoi couvrir les pannes attendues {regles.pieces === 80 ? "8 fois sur 10" : `${regles.pieces} % du temps`}.</p>
            {plan.pieces.length === 0 ? (
              <p className="text-sm text-muted">Pas de pièce particulière : le stock habituel suffit.</p>
            ) : (
              <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {plan.pieces.map((p) => (
                  <li key={p.probleme} className="flex items-center gap-3 rounded-2xl border border-line px-3.5 py-2.5">
                    <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-mint font-serif text-lg font-semibold text-green">{p.prevoir}</span>
                    <span className="min-w-0 text-sm leading-tight">
                      <b className="block">{p.piece}</b>
                      <span className="text-xs text-muted">≈ {nb(p.attendu, 2)} panne{p.attendu >= 2 ? "s" : ""} de {p.label.toLowerCase()} attendue{p.attendu >= 2 ? "s" : ""}</span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>

      {pannes.length > 0 && (
        <Card className="mb-6 p-5 sm:p-6">
          <h2 className="font-serif text-2xl">Pannes à réparer maintenant</h2>
          <p className="mt-0.5 mb-4 text-sm text-muted">Signalées par les citoyens en fin de trajet, les plus graves d'abord.</p>
          <PanneList pannes={pannes} showStation />
        </Card>
      )}

      <Card className="mb-6 p-5 sm:p-6">
        <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="font-serif text-2xl">Tout le parc</h2>
            <p className="mt-0.5 text-sm text-muted">Risque de panne sur 7 jours de chaque type de véhicule, station par station. Cliquez pour la voir sur la carte.</p>
          </div>
          <span className="text-xs text-muted">Le bus, entretenu par la ville, n'est pas concerné.</span>
        </div>
        <RiskTable lignes={showAll ? plan.lignes : plan.lignes.slice(0, 8)} onPick={showOnMap} />
        {plan.lignes.length > 8 && (
          <button type="button" onClick={() => setShowAll((v) => !v)} className="mt-3 cursor-pointer text-sm font-semibold text-green hover:underline">
            {showAll ? "Voir moins" : `Voir les ${plan.lignes.length} lignes`}
          </button>
        )}
      </Card>

      <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-2">
        <Controle c={controle} />
        <div className="flex flex-col gap-5">
          <Historique history={history} />
          <details className="group rounded-[1.75rem] border border-line bg-paper p-6">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-3 font-serif text-2xl">
              <span className="flex items-center gap-2.5">
                <Info className="size-5 text-green" /> Comment le risque est calculé
              </span>
              <Plus className="size-5 text-muted transition group-open:rotate-45" />
            </summary>
            <ol className="mt-4 space-y-3 text-sm leading-relaxed text-ink/75">
              <li>
                <b className="text-ink">1. L'usure, ce sont les kilomètres.</b> Chaque panne signalée en fin de trajet est rattachée au type du véhicule et à la station d'où il est parti. Taux du réseau :{" "}
                {Object.entries(regles.taux_reseau)
                  .map(([t, v]) => `${nb(v, 2)} pannes pour 1 000 km (${NOMS[t][1]})`)
                  .join(", ")}
                . Les mois récents comptent davantage (demi-vie de {regles.demi_vie} jours).
              </li>
              <li>
                <b className="text-ink">2. Chaque station a son taux.</b> Estimation bayésienne (loi Gamma-Poisson) : ses pannes et ses km, complétés par {regles.prior} pannes « fictives » au taux du réseau. Peu
                d'historique : proche du réseau ; beaucoup de km : son propre taux.
              </li>
              <li>
                <b className="text-ink">3. L'usage de la semaine.</b> Départs prévus par le modèle de demande × km moyen d'un trajet depuis la station.
              </li>
              <li>
                <b className="text-ink">4. Le risque.</b> Pannes attendues λ = taux × km prévus ; probabilité d'au moins une panne = 1 − e<sup>−λ</sup>. Élevé à partir de {regles.eleve} %, moyen à partir de {regles.moyen} %.
              </li>
              <li>
                <b className="text-ink">5. Les répétitions.</b> Sur {regles.fenetre} jours, un même problème bien plus fréquent que prévu dans une station (test de Poisson, moins de 5 % de chances que ce soit le hasard)
                signale une cause commune.
              </li>
            </ol>
          </details>
        </div>
      </div>
    </>
  );
}

Maintenance.layout = adminLayout;
