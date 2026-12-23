// Rééquilibrage des stations (IA, sprint 3) : le modèle de demande prévoit les prochaines heures, la ville propose
// quels véhicules déplacer, d'où et vers où ; l'IA rédige la feuille de route de l'équipe terrain.
// Le calcul est dans mobilite/ia/reequilibrage.py.
import { useEffect, useMemo, useState } from "react";
import { Head, router } from "@inertiajs/react";
import { AnimatePresence, motion } from "motion/react";
import { AlertTriangle, ArrowLeft, ArrowRight, Bike, Check, CircleCheck, Clock3, Info, LoaderCircle, PackagePlus, Plus, RefreshCw, Route, Shuffle, Sparkles, Truck, Undo2, Wrench } from "lucide-react";
import { RedactionIA, Segmented, Stepper, Tile } from "../../components/IaKit";
import StationMap from "../../components/StationMap";
import { adminLayout } from "../../layouts/AppShell";
import { Badge, Btn, Card, PageHeader, STATION_ICONS, cn, ease, fmtRelative, fmtTime } from "../../lib/ui";

const NOMS = { velo: ["vélo", "vélos"], trottinette: ["trottinette", "trottinettes"], scooter: ["scooter", "scooters"] };
const veh = (type, n) => `${n} ${NOMS[type]?.[n > 1 ? 1 : 0] ?? type}`;
const nb = (x) => (Number.isInteger(x) ? String(x) : x.toFixed(1).replace(/\.0$/, "").replace(".", ","));
const avant = (texte) => (texte === "maintenant" ? "tout de suite" : `avant ${texte.replace("vers ", "")}`);

const ETAT = {
  manque: { label: "En manque", tone: "coral", pin: "empty", color: "#e0603a" },
  surplus: { label: "Surplus", tone: "green", pin: "surplus", color: "#087a5b" },
  equilibre: { label: "Équilibrée", tone: "muted", pin: "calm", color: "#9aa8a3" },
};

/** Un déplacement proposé : d'où, vers où, pourquoi ; « C'est fait » met à jour le stock des deux stations. */
function MoveCard({ mv, active, onHover, onFocus, onDone, busy }) {
  const [n, setN] = useState(mv.nombre);
  useEffect(() => setN(mv.nombre), [mv.nombre]);
  const Icon = STATION_ICONS[mv.type] || Bike;
  return (
    <motion.li
      layout
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, x: 60, transition: { duration: 0.25 } }}
      transition={{ duration: 0.35, ease }}
      onMouseEnter={() => onHover(mv.id)}
      onMouseLeave={() => onHover(null)}
      onClick={(e) => !e.target.closest("button") && onFocus(mv)}
      className={cn("cursor-pointer rounded-[1.4rem] border p-4 transition-[border-color,box-shadow,background-color]", active ? "border-deep/30 bg-pale/60 shadow-[0_14px_36px_#15362e14]" : "border-line bg-paper")}
    >
      <div className="flex items-start gap-3">
        <span className={cn("grid size-11 shrink-0 place-items-center rounded-2xl", mv.urgent ? "bg-coral/15 text-[#b4532f]" : "bg-mint text-green")}>
          <Icon className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <b className="text-[15px]">{veh(mv.type, mv.nombre)}</b>
            {mv.urgent ? (
              <Badge tone="coral" dot>
                Urgent · {avant(mv.avant_texte)}
              </Badge>
            ) : (
              <Badge tone="muted">
                <Clock3 className="size-3" /> {avant(mv.avant_texte)}
              </Badge>
            )}
          </div>
          <p className="mt-1 flex flex-wrap items-center gap-x-1.5 text-sm font-semibold">
            {mv.depart.name} <ArrowRight className="size-3.5 text-muted" /> {mv.arrivee.name}
            <span className="font-normal text-muted">· {nb(mv.distance_km)} km</span>
          </p>
        </div>
      </div>
      <p className="mt-3 flex gap-2 rounded-xl bg-ink/[0.035] px-3 py-2 text-[13px] leading-snug text-ink/75">
        <Sparkles className="mt-0.5 size-3.5 shrink-0 text-green" /> {mv.raison}
      </p>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <Stepper value={n} min={1} max={Math.max(1, mv.disponibles)} onChange={setN} />
          <span className="text-xs text-muted">
            sur {mv.disponibles} à {mv.depart.name}
          </span>
        </div>
        <Btn size="sm" icon={busy ? LoaderCircle : Check} onClick={() => onDone(mv, n)} disabled={busy} className={busy ? "[&_svg]:animate-spin" : ""}>
          C'est fait
        </Btn>
      </div>
    </motion.li>
  );
}

/** Courbe de la disponibilité prévue heure par heure, avec le seuil de sécurité en pointillés. */
function Sparkline({ points, garde, color }) {
  const W = 160;
  const H = 30;
  const vals = points.map((p) => p.dispo);
  const top = Math.max(garde + 1, ...vals) * 1.15;
  const x = (i) => (i / Math.max(1, vals.length - 1)) * W;
  const y = (v) => H - 2 - (v / top) * (H - 4);
  const line = vals.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="mt-1 h-7 w-full" aria-hidden>
      <path d={`${line}L${W},${H}L0,${H}Z`} fill={color} fillOpacity="0.1" />
      <line x1="0" x2={W} y1={y(garde)} y2={y(garde)} stroke="#e0603a" strokeOpacity="0.55" strokeDasharray="3 3" vectorEffect="non-scaling-stroke" />
      <path d={line} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

function TypeRow({ t, garde }) {
  const Icon = STATION_ICONS[t.type] || Bike;
  const color = t.besoin ? "#e0603a" : t.excedent ? "#087a5b" : "#7d8d87";
  return (
    <li className="flex items-start gap-3">
      <Icon className="mt-0.5 size-4 shrink-0 text-muted" />
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline justify-between gap-2 text-sm">
          <span className="min-w-0 truncate">
            <b className="tabular-nums">{t.actuel}</b> <span className="text-muted">{NOMS[t.type]?.[t.actuel > 1 ? 1 : 0]}</span>
            <span className="text-muted" title={`Estimation prudente : 8 fois sur 10, il en restera au moins ${t.pire} sur l'horizon.`}>
              {" "}
              · au pire {t.pire}
            </span>
            {t.maintenance > 0 && (
              <span className="ml-1.5 inline-flex items-center gap-0.5 align-middle text-xs font-semibold text-[#9a6c0c]" title={`${t.maintenance} en réparation`}>
                <Wrench className="size-3" />
                {t.maintenance}
              </span>
            )}
          </span>
          {t.besoin > 0 ? (
            <span className="shrink-0 rounded-full bg-coral/15 px-2 py-0.5 text-[11px] font-bold text-[#b4532f]">+{t.besoin} à apporter</span>
          ) : t.donne > 0 ? (
            <span className="shrink-0 rounded-full bg-mint px-2 py-0.5 text-[11px] font-bold text-green">−{t.donne} partent</span>
          ) : t.excedent > 0 ? (
            <span className="shrink-0 rounded-full bg-ink/5 px-2 py-0.5 text-[11px] font-semibold text-muted">{t.excedent} en trop</span>
          ) : null}
        </div>
        <Sparkline points={t.profil} garde={garde} color={color} />
      </div>
    </li>
  );
}

function StationCard({ s, garde, selected, onSelect }) {
  const e = ETAT[s.etat];
  return (
    <button
      type="button"
      id={`station-${s.id}`}
      onClick={() => onSelect(s)}
      className={cn("flex h-full w-full min-w-0 cursor-pointer flex-col rounded-[1.4rem] border bg-paper p-4 text-left transition hover:shadow-[0_14px_36px_#15362e12]", selected ? "border-deep/40 ring-4 ring-lime/50" : "border-line")}
    >
      <div className="flex items-center justify-between gap-2">
        <b className="truncate">{s.name}</b>
        <Badge tone={e.tone} dot>
          {e.label}
        </Badge>
      </div>
      <ul className="mt-3 space-y-3">
        {s.types.map((t) => (
          <TypeRow key={t.type} t={t} garde={garde} />
        ))}
      </ul>
    </button>
  );
}

function Historique({ history, params }) {
  const [undoing, setUndoing] = useState(null);
  if (!history.length) return null;
  return (
    <Card className="p-6">
      <h2 className="font-serif text-2xl">Déplacements récents</h2>
      <p className="mt-0.5 mb-4 text-sm text-muted">Les 7 derniers jours. Une erreur ? Annulez dans les 2 heures : les véhicules reviennent à leur station.</p>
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
                  {veh(h.type, h.units)} · {h.from} <ArrowRight className="inline size-3.5 text-muted" /> {h.to}
                </p>
                <p className="text-xs text-muted">
                  {fmtRelative(h.date)}
                  {h.by && ` · par ${h.by}`}
                  {h.ai && " · proposé par l'IA"}
                </p>
              </div>
              {h.undo_url && (
                <Btn
                  size="sm"
                  variant="ghost"
                  icon={undoing === h.id ? LoaderCircle : Undo2}
                  disabled={undoing != null}
                  onClick={() => router.post(h.undo_url, params, { forceFormData: true, preserveScroll: true, onStart: () => setUndoing(h.id), onFinish: () => setUndoing(null) })}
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

export default function Reequilibrage({ plan, horizons, gardes, history, urls }) {
  const { horizon, garde, resume, regles } = plan;
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(null);
  const [hover, setHover] = useState(null);
  const [selected, setSelected] = useState(null);
  const [focus, setFocus] = useState(null);
  const params = { horizon, garde };

  const reload = (next) =>
    router.get(urls.self, { ...params, ...next }, { preserveScroll: true, preserveState: true, replace: true, onStart: () => setLoading(true), onFinish: () => setLoading(false) });
  const refresh = () => router.reload({ only: ["plan", "history"], onStart: () => setLoading(true), onFinish: () => setLoading(false) });
  const done = (mv, n) =>
    router.post(
      urls.faire,
      { depart: mv.depart.id, arrivee: mv.arrivee.id, type: mv.type, nombre: n, raison: mv.raison, ia: 1, ...params },
      { forceFormData: true, preserveScroll: true, onStart: () => setBusy(mv.id), onFinish: () => setBusy(null) },
    );

  // Carte : couleur des stations selon leur état, courbes des déplacements, cadrage sur ce qui bouge.
  const stations = useMemo(
    () => plan.stations.map((s) => ({ ...s, pin: { kind: ETAT[s.etat].pin, badge: s.types.reduce((n, t) => n + t.actuel, 0) } })),
    [plan],
  );
  const moves = useMemo(
    () =>
      plan.deplacements.map((m) => ({
        id: m.id,
        from: [m.depart.lat, m.depart.lng],
        to: [m.arrivee.lat, m.arrivee.lng],
        count: m.nombre,
        urgent: m.urgent,
        label: `${veh(m.type, m.nombre)} · ${m.depart.name} → ${m.arrivee.name}`,
      })),
    [plan],
  );
  const planKey = plan.deplacements.map((m) => `${m.id}:${m.nombre}`).join("|");
  const overview = useMemo(() => (moves.length ? moves.flatMap((m) => [m.from, m.to]) : null), [planKey]);
  useEffect(() => setFocus(overview), [overview]);

  const pick = (id) => {
    setSelected(id);
    document.getElementById(`station-${id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  };
  const hotStations = plan.stations.filter((s) => s.etat !== "equilibre");
  const calmStations = plan.stations.filter((s) => s.etat === "equilibre");

  return (
    <>
      <Head title="Rééquilibrage" />
      <PageHeader eyebrow="Gestion · IA" title="Rééquilibrage" subtitle="Le modèle prévoit la demande des prochaines heures et propose quels véhicules déplacer, d'où et vers où, avant que des stations se vident." icon={Shuffle}>
        <Btn href={urls.back} variant="ghost" icon={ArrowLeft}>
          Mobilité
        </Btn>
      </PageHeader>

      {/* Réglages */}
      <Card className="mb-6 flex flex-wrap items-end justify-between gap-x-8 gap-y-5 p-5 sm:px-6">
        <div className="flex flex-wrap gap-x-8 gap-y-5">
          <Segmented id="seg-horizon" label="Prévoir sur" options={horizons} value={horizon} onChange={(h) => reload({ horizon: h })} format={(h) => `${h} h`} />
          <Segmented
            id="seg-garde"
            label="Seuil de sécurité"
            hint="véhicules à garder au minimum par type"
            options={gardes}
            value={garde}
            onChange={(g) => reload({ garde: g })}
            format={(g) => String(g)}
          />
        </div>
        <div className="flex items-center gap-3 text-xs text-muted">
          {loading ? (
            <span className="flex items-center gap-1.5 font-semibold text-green">
              <LoaderCircle className="size-4 animate-spin" /> Calcul en cours…
            </span>
          ) : (
            <span>Prévision calculée à {fmtTime(plan.calcule_le)}</span>
          )}
          <Btn size="sm" variant="ghost" icon={RefreshCw} onClick={refresh} disabled={loading}>
            Recalculer
          </Btn>
        </div>
      </Card>

      {!plan.modele && (
        <p className="mb-6 flex items-start gap-2 rounded-[1.25rem] border border-[#d99a16]/40 bg-[#f4c95d]/15 px-4 py-3 text-sm text-[#7a5a10]">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" /> Pas encore assez de trajets pour entraîner le modèle de demande : le plan ne regarde que le stock actuel et les réservations déjà faites.
        </p>
      )}

      <div className={cn("transition-opacity duration-300", loading && "pointer-events-none opacity-60")}>
        {/* Chiffres clés */}
        <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Tile dark icon={Truck} value={resume.vehicules} label={resume.vehicules > 1 ? "véhicules à déplacer" : "véhicule à déplacer"} sub={`${resume.deplacements} trajet${resume.deplacements > 1 ? "s" : ""} de camionnette`} />
          <Tile icon={AlertTriangle} value={resume.manques} label={resume.manques > 1 ? "manques prévus" : "manque prévu"} sub={`${resume.couverts} couvert${resume.couverts > 1 ? "s" : ""} par le plan`} hot={resume.manques > resume.couverts} />
          <Tile icon={Clock3} value={resume.urgents} label={resume.urgents > 1 ? "urgents (moins de 3 h)" : "urgent (moins de 3 h)"} hot={resume.urgents > 0} />
          <Tile icon={Route} value={nb(resume.km)} label="km à parcourir" sub={`${resume.surplus} véhicule${resume.surplus > 1 ? "s" : ""} encore en surplus`} />
        </div>

        {/* Carte + déplacements proposés */}
        <div className="mb-6 grid grid-cols-1 items-start gap-5 xl:grid-cols-[1.2fr_1fr]">
          <Card className="overflow-hidden p-2 xl:sticky xl:top-6">
            <StationMap stations={stations} moves={moves} activeMove={hover} focus={focus} onPick={pick} className="h-[22rem] rounded-[1.4rem] sm:h-[28rem] xl:h-[34rem]" />
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 px-4 py-3 text-xs text-muted">
              {Object.values(ETAT).map((e) => (
                <span key={e.label} className="flex items-center gap-1.5">
                  <i className="size-2.5 rounded-full" style={{ background: e.color }} /> {e.label}
                </span>
              ))}
              <span className="flex items-center gap-1.5">
                <i className="h-0.5 w-4 rounded-full bg-[#e0603a]" /> urgent
              </span>
              <span className="flex items-center gap-1.5">
                <i className="h-0.5 w-4 rounded-full bg-green" /> à prévoir
              </span>
              {moves.length > 0 && (
                <button type="button" onClick={() => setFocus(overview && [...overview])} className="ml-auto cursor-pointer font-semibold text-green hover:underline">
                  Voir tous les déplacements
                </button>
              )}
            </div>
          </Card>

          <div className="flex flex-col gap-5">
            <Card className="p-5 sm:p-6">
              <h2 className="flex items-center gap-2.5 font-serif text-2xl">
                Déplacements proposés
                <span className="rounded-full bg-deep px-2 py-0.5 font-sans text-xs font-bold text-lime">{plan.deplacements.length}</span>
              </h2>
              <p className="mt-0.5 mb-4 text-sm text-muted">Les plus urgents d'abord. Ajustez le nombre si besoin, puis « C'est fait » quand l'équipe a livré.</p>
              {plan.deplacements.length === 0 ? (
                <div className="grid place-items-center rounded-[1.4rem] border border-dashed border-line bg-pale/50 px-6 py-10 text-center">
                  <span className="mb-4 grid size-14 place-items-center rounded-full bg-mint text-green">
                    <CircleCheck className="size-7" />
                  </span>
                  <p className="font-serif text-xl">Rien à déplacer</p>
                  <p className="mt-1.5 max-w-xs text-sm text-muted">
                    Toutes les stations gardent au moins {garde} véhicule{garde > 1 ? "s" : ""} de chaque type sur les {horizon} prochaines heures.
                  </p>
                </div>
              ) : (
                <ul className="flex flex-col gap-3">
                  <AnimatePresence initial={false}>
                    {plan.deplacements.map((mv) => (
                      <MoveCard key={mv.id} mv={mv} active={hover === mv.id} onHover={setHover} onFocus={(m) => setFocus([[m.depart.lat, m.depart.lng], [m.arrivee.lat, m.arrivee.lng]])} onDone={done} busy={busy === mv.id} />
                    ))}
                  </AnimatePresence>
                </ul>
              )}
            </Card>

            {plan.non_couverts.length > 0 && (
              <section className="rounded-[1.75rem] border border-[#d99a16]/40 bg-[#fbf3dc] p-5 sm:p-6">
                <h2 className="flex items-center gap-2.5 font-serif text-xl text-[#6b4f0e]">
                  <PackagePlus className="size-5" /> Manques sans station proche
                </h2>
                <ul className="mt-3 space-y-3">
                  {plan.non_couverts.map((n) => (
                    <li key={`${n.station.id}-${n.type}`} className="rounded-2xl bg-paper/80 px-4 py-3 text-sm">
                      <p className="font-semibold">
                        {n.station.name} · {veh(n.type, n.manque)} {n.urgent && <Badge tone="coral">Urgent</Badge>}
                      </p>
                      <p className="mt-0.5 text-muted">{n.raison}</p>
                      <p className="mt-1 text-[#7a5a10]">{n.conseil}</p>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            <RedactionIA
              url={`${urls.feuille}?horizon=${horizon}&garde=${garde}`}
              resetKey={`${planKey}/${horizon}/${garde}`}
              empty={plan.deplacements.length === 0}
              emptyLabel="Rien à déplacer pour l'instant"
              icon={Truck}
              title="Feuille de route de l'équipe"
              subtitle="L'ordre de tournée est calculé ; l'IA le met en mots pour la camionnette."
              loading="L'IA prépare la tournée…"
              copiedLabel="Copiée"
              iaNote="Rédigée par l'IA à partir du plan : vérifiez avant de partir."
              fallbackNote="IA indisponible : feuille composée automatiquement à partir du plan."
            />
          </div>
        </div>

        {/* Prévision station par station */}
        <Card className="mb-6 p-5 sm:p-6">
          <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
            <div>
              <h2 className="font-serif text-2xl">Prévision par station</h2>
              <p className="mt-0.5 text-sm text-muted">
                Disponibilité attendue heure par heure sur {horizon} h. Pointillés rouges : le seuil de sécurité ({garde}). « Au pire » : ce qu'il restera au moins, 8 fois sur 10.
              </p>
            </div>
            <span className="text-xs text-muted">Le bus, conduit par la ville, n'est pas concerné.</span>
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {[...hotStations, ...calmStations].map((s) => (
              <StationCard key={s.id} s={s} garde={garde} selected={selected === s.id} onSelect={(st) => (setSelected(st.id), setFocus([[st.lat, st.lng]]))} />
            ))}
          </div>
        </Card>

        <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-2">
          <Historique history={history} params={params} />
          <details className={cn("group rounded-[1.75rem] border border-line bg-paper p-6", !history.length && "xl:col-span-2")}>
            <summary className="flex cursor-pointer list-none items-center justify-between gap-3 font-serif text-2xl">
              <span className="flex items-center gap-2.5">
                <Info className="size-5 text-green" /> Comment le plan est calculé
              </span>
              <Plus className="size-5 text-muted transition group-open:rotate-45" />
            </summary>
            <ol className="mt-4 space-y-3 text-sm leading-relaxed text-ink/75">
              <li>
                <b className="text-ink">1. Prévoir.</b> Le modèle de demande (gradient boosting, loi de Poisson, entraîné sur l'historique des réservations) prévoit heure par heure les départs et les retours de
                chaque station, en tenant compte des réservations déjà faites.
              </li>
              <li>
                <b className="text-ink">2. Estimer prudemment.</b> Retours moins départs suivent une loi de Skellam (différence de deux lois de Poisson) : on retient le stock qu'on aura au moins{" "}
                {regles.confiance === 80 ? "8 fois sur 10" : `${regles.confiance} % du temps`}.
              </li>
              <li>
                <b className="text-ink">3. Repérer.</b> Une station est en manque si ce stock prudent passe sous {regles.garde} ; elle a du surplus si elle en garde {regles.garde + 1} au pire moment et
                au moins {regles.reste_donneur} tout de suite (elle ne devient jamais « bientôt vide »).
              </li>
              <li>
                <b className="text-ink">4. Affecter.</b> Les échéances les plus proches d'abord : chaque manque est servi par la station en surplus la plus proche, à moins de {regles.rayon_km} km.
                Au-delà, la ville conseille d'ajouter des véhicules. L'IA rédige ensuite la feuille de route de l'équipe.
              </li>
            </ol>
          </details>
        </div>
      </div>
    </>
  );
}

Reequilibrage.layout = adminLayout;
