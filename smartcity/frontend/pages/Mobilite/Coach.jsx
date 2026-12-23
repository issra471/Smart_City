// Mon coach éco (IA, sprint 3) : message personnel rédigé par l'IA, bilan du mois, prochain badge et tous les badges.
// Les chiffres et les badges sont calculés par la ville (mobilite/badges.py) ; l'IA ne fait que les mettre en mots.
import { useEffect, useState } from "react";
import { Head, usePage } from "@inertiajs/react";
import { motion } from "motion/react";
import { ArrowDownRight, ArrowUpRight, Bike, CalendarDays, Compass, Droplet, Footprints, Globe, Landmark, Leaf, Lock, Repeat, Shuffle, Sparkles, Sprout, Trees, Trophy } from "lucide-react";
import { appLayout } from "../../layouts/AppShell";
import { Btn, Card, PageHeader, STATION_ICONS, cn, ease, fmtDate } from "../../lib/ui";

const ICONES = { footprints: Footprints, repeat: Repeat, landmark: Landmark, leaf: Leaf, sprout: Sprout, globe: Globe, compass: Compass, shuffle: Shuffle, calendar: CalendarDays };
const nb = (x, d = 1) => (Number.isInteger(x) ? String(x) : x.toFixed(d).replace(/\.0+$/, "").replace(".", ","));

/** Message du coach : chargé après la page (l'IA prend quelques secondes), avec un effet d'écriture. */
function MessageCoach({ url }) {
  const [state, setState] = useState({ loading: true, text: "", ia: false });
  const [shown, setShown] = useState(0);

  useEffect(() => {
    let alive = true;
    fetch(url, { credentials: "same-origin" })
      .then((r) => r.json())
      .then((d) => alive && setState({ loading: false, text: d.message || d.erreur || "", ia: !!d.ia }))
      .catch(() => alive && setState({ loading: false, text: "Le coach n'est pas joignable pour le moment. Vos chiffres ci-dessous restent à jour.", ia: false }));
    return () => (alive = false);
  }, [url]);

  useEffect(() => {
    if (!state.text) return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return setShown(state.text.length);
    setShown(0);
    const t = setInterval(() => setShown((n) => (n >= state.text.length ? (clearInterval(t), n) : n + 3)), 16);
    return () => clearInterval(t);
  }, [state.text]);

  return (
    <div className="relative">
      <div className="flex items-center gap-3">
        <span className="grid size-11 place-items-center rounded-2xl bg-lime text-deep shadow-[0_0_0_6px_rgba(200,240,110,0.12)]">
          <Sparkles className="size-5" />
        </span>
        <div>
          <p className="font-semibold">Votre coach éco</p>
          <p className="text-xs text-paper/55">{state.loading ? "Prépare votre bilan…" : state.ia ? "Message du jour, rédigé par l'IA" : "Message du jour"}</p>
        </div>
      </div>
      {state.loading ? (
        <div className="mt-5 space-y-2.5" aria-label="Chargement du message">
          {[92, 100, 78].map((w, i) => (
            <div key={i} className="h-3.5 animate-pulse rounded-full bg-white/10" style={{ width: `${w}%`, animationDelay: `${i * 120}ms` }} />
          ))}
        </div>
      ) : (
        <p className="mt-5 text-[17px] leading-relaxed text-paper/90" aria-live="polite">
          {state.text.slice(0, shown)}
          {shown < state.text.length && <span className="ml-0.5 inline-block h-4 w-0.5 translate-y-0.5 animate-pulse bg-lime" />}
        </p>
      )}
    </div>
  );
}

/** Comparaison au mois dernier ; si ce mois-ci est encore vide, on rappelle simplement le mois dernier. */
function Delta({ now, before, moisAvant }) {
  if (!before && !now) return <span className="text-[11px] text-paper/45">—</span>;
  if (!before) return <span className="text-[11px] font-semibold text-lime">nouveau ce mois</span>;
  if (!now) return <span className="text-[11px] text-paper/55">{moisAvant} : {nb(before)}</span>;
  const pct = Math.round(((now - before) / before) * 100);
  const up = pct >= 0;
  const Icon = up ? ArrowUpRight : ArrowDownRight;
  return (
    <span className={cn("inline-flex items-center gap-0.5 text-[11px] font-semibold whitespace-nowrap", up ? "text-lime" : "text-[#ffb59a]")} title={`${moisAvant} : ${nb(before)}`}>
      <Icon className="size-3.5" />
      {up ? "+" : ""}
      {pct} % <span className="font-normal text-paper/50">vs {moisAvant}</span>
    </span>
  );
}

function Anneau({ value, size = 112, stroke = 10, children }) {
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative grid place-items-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="currentColor" strokeWidth={stroke} className="text-ink/[0.07]" />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke="currentColor"
          strokeWidth={stroke}
          strokeLinecap="round"
          className="text-green"
          strokeDasharray={c}
          initial={{ strokeDashoffset: c }}
          animate={{ strokeDashoffset: c * (1 - value) }}
          transition={{ duration: 1.1, ease }}
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center">{children}</div>
    </div>
  );
}

function BadgeTile({ b, i }) {
  const Icon = ICONES[b.icone] || Trophy;
  return (
    <motion.li
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: 0.04 * i, duration: 0.4, ease }}
      className={cn("flex items-center gap-3.5 rounded-3xl border p-3.5", b.gagne ? "border-green/30 bg-mint/40" : "border-line bg-paper")}
    >
      <span className={cn("grid size-14 shrink-0 place-items-center rounded-2xl", b.gagne ? "bg-deep text-lime shadow-[0_8px_20px_-8px_rgba(8,122,91,0.6)]" : "bg-ink/[0.05] text-ink/30")}>
        {b.gagne ? <Icon className="size-7" /> : <Lock className="size-6" />}
      </span>
      <div className="min-w-0 flex-1">
        <p className={cn("text-sm leading-tight font-semibold", !b.gagne && "text-ink/70")}>{b.nom}</p>
        <p className="mt-0.5 text-xs leading-snug text-muted">{b.but}</p>
        {b.gagne ? (
          <p className="mt-1.5 text-[11px] font-semibold text-green">✓ Obtenu le {fmtDate(b.obtenu_le)}</p>
        ) : (
          <div className="mt-2">
            <div className="h-1.5 overflow-hidden rounded-full bg-ink/[0.07]">
              <motion.div initial={{ width: 0 }} animate={{ width: `${b.progression * 100}%` }} transition={{ duration: 0.9, delay: 0.05 * i, ease }} className="h-full rounded-full bg-green/70" />
            </div>
            <p className="mt-1 text-[11px] font-medium text-ink/60">
              Plus que {nb(b.reste)} {b.unite}
            </p>
          </div>
        )}
      </div>
    </motion.li>
  );
}

function Historique({ mois }) {
  const max = Math.max(0.1, ...mois.map((m) => m.co2));
  return (
    <div className="flex h-44 items-end gap-2 sm:gap-3">
      {mois.map((m, i) => {
        const last = i === mois.length - 1;
        return (
          <div key={m.mois_long} className="flex h-full flex-1 flex-col items-center justify-end gap-1.5" title={`${m.mois_long} : ${nb(m.co2)} kg de CO₂, ${m.trajets} trajet(s)`}>
            <span className={cn("text-[11px] font-semibold", last ? "text-green" : "text-muted")}>{m.co2 > 0 ? nb(m.co2) : ""}</span>
            <motion.div
              initial={{ height: 0 }}
              animate={{ height: `${Math.max(m.co2 > 0 ? 6 : 2, (m.co2 / max) * 100)}%` }}
              transition={{ duration: 0.8, delay: 0.06 * i, ease }}
              className={cn("w-full max-w-12 rounded-t-xl", last ? "bg-green" : m.co2 > 0 ? "bg-green/30" : "bg-ink/[0.06]")}
            />
            <span className={cn("text-xs capitalize", last ? "font-semibold text-ink" : "text-muted")}>{m.mois}</span>
          </div>
        );
      })}
    </div>
  );
}

export default function Coach({ bilan, message_url }) {
  const { urls } = usePage().props;
  const { total, ce_mois, mois_dernier, prochain, badges, gagnes, historique, par_vehicule } = bilan;
  const NextIcon = prochain ? ICONES[prochain.icone] || Trophy : Trophy;

  return (
    <>
      <Head title="Mon coach éco" />
      <PageHeader eyebrow="Mobilité durable" title="Mon coach éco" subtitle="Votre impact sur le climat, vos badges et le prochain objectif à atteindre." icon={Leaf} />

      {/* Message du coach + chiffres du mois */}
      <section className="grain relative overflow-hidden rounded-[2rem] bg-deep p-6 text-paper sm:p-8">
        <div aria-hidden="true" className="absolute -top-28 -right-20 size-72 animate-blob rounded-full bg-green/45 blur-3xl" />
        <div className="relative grid gap-8 lg:grid-cols-[1.4fr_1fr] lg:items-center">
          <MessageCoach url={message_url} />
          <div className="grid grid-cols-3 gap-2.5 sm:gap-3">
            {[
              { label: "Trajets", value: ce_mois.trajets, before: mois_dernier.trajets, unit: "trajets" },
              { label: "km parcourus", value: ce_mois.km, before: mois_dernier.km, unit: "km" },
              { label: "kg CO₂ évités", value: ce_mois.co2, before: mois_dernier.co2, unit: "kg" },
            ].map((s) => (
              <div key={s.label} className="rounded-2xl bg-white/[0.07] p-3.5 sm:p-4">
                <p className="font-serif text-3xl leading-none sm:text-4xl">{nb(s.value)}</p>
                <p className="mt-1.5 text-xs text-paper/60">{s.label}</p>
                <div className="mt-2">
                  <Delta now={s.value} before={s.before} moisAvant={mois_dernier.court} />
                </div>
              </div>
            ))}
            <p className="col-span-3 text-xs text-paper/45">Bilan de {ce_mois.nom}</p>
          </div>
        </div>
      </section>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_1.35fr]">
        {/* Prochain badge */}
        <Card className="flex flex-col p-6 sm:p-7">
          <p className="text-xs font-semibold tracking-[0.14em] text-green uppercase">Prochain objectif</p>
          {prochain ? (
            <div className="mt-4 flex flex-1 items-center gap-6">
              <Anneau value={prochain.progression}>
                <NextIcon className="size-9 text-green" />
              </Anneau>
              <div className="min-w-0">
                <h2 className="font-serif text-2xl leading-tight">{prochain.nom}</h2>
                <p className="mt-1 text-sm text-muted">{prochain.but}</p>
                <p className="mt-3 text-lg">
                  Plus que{" "}
                  <b className="text-green">
                    {nb(prochain.reste)} {prochain.unite}
                  </b>
                </p>
                <p className="mt-1 text-xs text-muted">
                  {nb(prochain.valeur)} sur {prochain.seuil} · {Math.round(prochain.progression * 100)} %
                </p>
              </div>
            </div>
          ) : (
            <div className="mt-4 flex flex-1 items-center gap-4">
              <span className="grid size-16 place-items-center rounded-2xl bg-lime text-deep">
                <Trophy className="size-8" />
              </span>
              <p className="font-serif text-2xl leading-tight">Tous les badges sont à vous. Bravo !</p>
            </div>
          )}
          {prochain?.conseil && (
            <p className="mt-5 flex items-start gap-2 rounded-2xl bg-mint/60 px-4 py-3 text-sm text-deep">
              <Sparkles className="mt-0.5 size-4 shrink-0 text-green" /> {prochain.conseil}
            </p>
          )}
          <Btn href={urls.mobilite} icon={Bike} className="mt-5 self-start">
            Réserver un trajet
          </Btn>
        </Card>

        {/* Historique */}
        <Card className="p-6 sm:p-7">
          <div className="flex flex-wrap items-end justify-between gap-2">
            <div>
              <p className="text-xs font-semibold tracking-[0.14em] text-green uppercase">CO₂ évité</p>
              <h2 className="mt-1 font-serif text-2xl">Vos six derniers mois</h2>
            </div>
            <p className="text-sm text-muted">
              <b className="text-ink">{nb(total.co2)} kg</b> depuis le début
            </p>
          </div>
          <div className="mt-6">
            <Historique mois={historique} />
          </div>
        </Card>
      </div>

      {/* Badges */}
      <Card className="mt-6 p-6 sm:p-7">
        <div className="mb-5 flex flex-wrap items-end justify-between gap-2">
          <div>
            <p className="text-xs font-semibold tracking-[0.14em] text-green uppercase">Badges de mobilité</p>
            <h2 className="mt-1 font-serif text-2xl">
              {gagnes} sur {badges.length} obtenus
            </h2>
          </div>
          <div className="h-2 w-40 overflow-hidden rounded-full bg-ink/[0.07]">
            <motion.div initial={{ width: 0 }} animate={{ width: `${(gagnes / badges.length) * 100}%` }} transition={{ duration: 1, ease }} className="h-full rounded-full bg-green" />
          </div>
        </div>
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {badges.map((b, i) => (
            <BadgeTile key={b.key} b={b} i={i} />
          ))}
        </ul>
      </Card>

      {/* Impact total */}
      <div className="mt-6 grid gap-6 lg:grid-cols-[1.35fr_1fr]">
        <Card className="p-6 sm:p-7">
          <p className="text-xs font-semibold tracking-[0.14em] text-green uppercase">Votre impact depuis le début</p>
          <div className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-4">
            {[
              { icon: Footprints, value: total.trajets, label: "trajets terminés" },
              { icon: Leaf, value: nb(total.co2), label: "kg de CO₂ évités" },
              { icon: Droplet, value: nb(total.essence), label: "litres d'essence économisés" },
              { icon: Trees, value: nb(total.arbres, 2), label: "arbres pendant un an" },
            ].map((s) => (
              <div key={s.label}>
                <s.icon className="size-5 text-green" />
                <p className="mt-2 font-serif text-3xl leading-none">{s.value}</p>
                <p className="mt-1 text-xs text-muted">{s.label}</p>
              </div>
            ))}
          </div>
        </Card>
        <Card className="p-6 sm:p-7">
          <p className="text-xs font-semibold tracking-[0.14em] text-green uppercase">Par véhicule</p>
          {par_vehicule.length === 0 ? (
            <p className="mt-4 text-sm text-muted">Aucun trajet terminé pour le moment.</p>
          ) : (
            <ul className="mt-4 space-y-3">
              {par_vehicule.map((v) => {
                const Icon = STATION_ICONS[v.type] || Bike;
                return (
                  <li key={v.type} className="flex items-center gap-3">
                    <span className="grid size-10 place-items-center rounded-xl bg-mint text-green">
                      <Icon className="size-5" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold">{v.label}</p>
                      <p className="text-xs text-muted">
                        {v.trajets} trajet{v.trajets > 1 && "s"} · {nb(v.km)} km
                      </p>
                    </div>
                    <p className="text-sm font-semibold text-green">{nb(v.co2)} kg</p>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}

Coach.layout = appLayout;
