// Statistiques de la mobilité : quand les citoyens roulent, où, quels trajets, quelles pannes, quelles réservations oubliées.
import { useMemo } from "react";
import { Head, Link, router } from "@inertiajs/react";
import { ArrowLeft, ArrowRight, Bike, CalendarCheck, ChartColumn, Clock3, Leaf, TimerOff, Wrench } from "lucide-react";
import { Bars, Heatmap, HBar } from "../../components/Charts";
import StationMap from "../../components/StationMap";
import { adminLayout } from "../../layouts/AppShell";
import { Card, Chips, PageHeader, STATION_ICONS, cn } from "../../lib/ui";

function Tile({ icon: Icon, value, label, hot, dark }) {
  return (
    <div className={cn("rounded-[1.5rem] p-5", dark ? "grain relative overflow-hidden bg-deep text-paper" : "border border-line bg-paper")}>
      <span className={cn("grid size-10 place-items-center rounded-2xl", dark ? "bg-lime text-deep" : hot ? "bg-coral/15 text-[#b4532f]" : "bg-mint text-green")}>
        <Icon className="size-5" />
      </span>
      <p className={cn("mt-4 font-serif text-4xl leading-none tabular-nums", hot && "text-[#b4532f]")}>{value}</p>
      <p className={cn("mt-1.5 text-sm", dark ? "text-paper/60" : "text-muted")}>{label}</p>
    </div>
  );
}

function Section({ title, hint, children, className }) {
  return (
    <Card className={cn("p-6", className)}>
      <h2 className="font-serif text-2xl">{title}</h2>
      {hint && <p className="mt-0.5 mb-5 text-sm text-muted">{hint}</p>}
      {children}
    </Card>
  );
}

export default function MobiliteStats({ period, periods, kpis, heatmap, days, by_hour, by_day, peak, stations, routes, breakdowns, noshow, urls }) {
  const setPeriod = (p) => router.get(window.location.pathname, { periode: p }, { preserveScroll: true, preserveState: true, replace: true });
  const empty = kpis.reservations === 0;

  const routeStations = useMemo(() => {
    const seen = new Map();
    for (const r of routes) {
      seen.set(r.from, { id: r.from, name: r.from, lat: r.from_pos[0], lng: r.from_pos[1] });
      seen.set(r.to, { id: r.to, name: r.to, lat: r.to_pos[0], lng: r.to_pos[1] });
    }
    return [...seen.values()];
  }, [routes]);
  const flows = useMemo(() => routes.map((r) => ({ from: r.from_pos, to: r.to_pos, count: r.count, label: `${r.from} → ${r.to}` })), [routes]);
  const maxStation = Math.max(1, ...stations.map((s) => s.total));
  const maxRoute = Math.max(1, ...routes.map((r) => r.count));
  const maxProblem = Math.max(1, ...breakdowns.problems.map((p) => p.count));
  const maxRate = Math.max(1, ...breakdowns.types.map((t) => t.rate));

  return (
    <>
      <Head title="Statistiques mobilité" />
      <Link href={urls.back} className="mb-5 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-muted hover:bg-mint hover:text-ink">
        <ArrowLeft className="size-4" /> Gestion mobilité
      </Link>
      <PageHeader eyebrow="Gestion" title="Statistiques" subtitle="Comment les citoyens utilisent la mobilité : heures de pointe, stations, trajets, pannes et réservations oubliées." icon={ChartColumn}>
        <Link href={urls.bilan} className="inline-flex items-center gap-2 rounded-full border border-line bg-paper px-5 py-2.75 text-sm font-semibold hover:border-ink/30">
          <Leaf className="size-4 text-green" /> Bilan écologique
        </Link>
      </PageHeader>

      <div className="mb-6">
        <Chips options={periods} value={period} onChange={setPeriod} />
      </div>

      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-5">
        <Tile icon={CalendarCheck} value={kpis.reservations} label="réservations" dark />
        <Tile icon={Bike} value={kpis.finished} label="trajets terminés" />
        <Tile icon={Clock3} value={kpis.avg_minutes != null ? `${kpis.avg_minutes} min` : "—"} label="durée moyenne d'un trajet" />
        <Tile icon={Wrench} value={kpis.breakdowns} label="pannes signalées" hot={kpis.breakdowns > 0} />
        <Tile icon={TimerOff} value={`${kpis.noshow_rate} %`} label="réservations non récupérées" hot={kpis.noshow_rate >= 10} />
      </div>

      {empty ? (
        <Card className="p-10 text-center text-muted">Aucune réservation sur cette période.</Card>
      ) : (
        <div className="flex flex-col gap-5">
          <Section
            title="Quand les citoyens roulent"
            hint={peak.day && `Créneau le plus chargé : ${peak.day.toLowerCase()} à ${peak.slot}h. Heure de pointe sur la semaine : ${peak.hour}h.`}
          >
            <Heatmap data={heatmap} days={days} />
            <div className="mt-8 grid gap-8 lg:grid-cols-[2fr_1fr]">
              <div>
                <p className="mb-3 text-sm font-semibold">Départs par heure</p>
                <Bars
                  values={by_hour}
                  labels={by_hour.map((_, h) => `${h}h`)}
                  tips={by_hour.map((v, h) => `${h}h : ${v} départ${v > 1 ? "s" : ""}`)}
                  highlight={peak.hour}
                  showLabel={(h) => h % 3 === 0 || h === peak.hour}
                  ariaLabel="Départs par heure de la journée"
                />
              </div>
              <div>
                <p className="mb-3 text-sm font-semibold">Départs par jour</p>
                <Bars
                  values={by_day}
                  labels={days.map((d) => d.slice(0, 3) + ".")}
                  tips={by_day.map((v, i) => `${days[i]} : ${v} départ${v > 1 ? "s" : ""}`)}
                  highlight={by_day.indexOf(Math.max(...by_day))}
                  ariaLabel="Départs par jour de la semaine"
                />
              </div>
            </div>
          </Section>

          <div className="grid items-start gap-5 xl:grid-cols-2">
            <Section title="Stations les plus utilisées" hint="Départs + arrivées sur la période.">
              <ul className="flex flex-col gap-4">
                {stations.map((s, i) => (
                  <HBar key={s.name} label={s.name} value={s.total} max={maxStation} strong={i === 0} sub={`${s.departs} départs · ${s.arrivals} arrivées`} />
                ))}
              </ul>
            </Section>

            <Section title="Trajets les plus fréquents" hint="Sur la carte, le trait est plus épais quand le trajet revient souvent.">
              <div className="mb-5 overflow-hidden rounded-2xl border border-line">
                <StationMap stations={routeStations} flows={flows} className="h-56" />
              </div>
              <ol className="flex flex-col gap-4">
                {routes.map((r, i) => (
                  <HBar
                    key={`${r.from}-${r.to}`}
                    label={
                      <span className="flex items-center gap-1.5 truncate">
                        <b className="mr-1 text-muted tabular-nums">{i + 1}.</b> {r.from} <ArrowRight className="size-3.5 shrink-0 text-green" /> {r.to}
                      </span>
                    }
                    value={r.count}
                    display={`${r.count} fois`}
                    max={maxRoute}
                    strong={i === 0}
                  />
                ))}
              </ol>
            </Section>
          </div>

          <div className="grid items-start gap-5 xl:grid-cols-2">
            <Section title="Véhicules qui tombent en panne" hint="Taux de panne = pannes ÷ trajets terminés avec ce type de véhicule.">
              {breakdowns.types.length === 0 ? (
                <p className="text-sm text-muted">Pas encore de trajet terminé en vélo, trottinette ou scooter.</p>
              ) : (
                <ul className="flex flex-col gap-4">
                  {breakdowns.types.map((t) => (
                    <HBar
                      key={t.type}
                      icon={STATION_ICONS[t.type]}
                      label={t.label}
                      value={t.rate}
                      display={`${String(t.rate).replace(".", ",")} %`}
                      max={maxRate}
                      strong={t.rate === maxRate}
                      sub={`${t.breakdowns} panne${t.breakdowns > 1 ? "s" : ""} sur ${t.trips} trajets`}
                    />
                  ))}
                </ul>
              )}
              {breakdowns.problems.length > 0 && (
                <div className="mt-6 grid gap-6 border-t border-line pt-5 sm:grid-cols-2">
                  <div>
                    <p className="mb-3 text-sm font-semibold">Problèmes les plus signalés</p>
                    <ul className="flex flex-col gap-3">
                      {breakdowns.problems.map((p) => (
                        <HBar key={p.label} label={p.label} value={p.count} max={maxProblem} />
                      ))}
                    </ul>
                  </div>
                  <div>
                    <p className="mb-3 text-sm font-semibold">Stations où l'on signale le plus</p>
                    <ul className="flex flex-col gap-2 text-sm">
                      {breakdowns.stations.map((s) => (
                        <li key={s.name} className="flex justify-between rounded-xl bg-pale px-3 py-2">
                          {s.name} <b className="tabular-nums">{s.count}</b>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}
            </Section>

            <Section title="Réservations jamais récupérées" hint="Créneau passé (départ + 30 min) sans que le QR ait été scanné. Les annulations ne comptent pas.">
              <div className="flex flex-wrap items-end gap-x-6 gap-y-2">
                <p className={cn("font-serif text-6xl leading-none tabular-nums", noshow.rate >= 10 ? "text-[#b4532f]" : "text-green")}>{noshow.rate} %</p>
                <p className="pb-1 text-sm text-muted">
                  {noshow.missed} non récupérée{noshow.missed > 1 ? "s" : ""} sur {noshow.missed + noshow.picked}
                </p>
              </div>
              <div className="mt-4 flex h-3 overflow-hidden rounded-full bg-ink/5" role="img" aria-label={`${noshow.picked} récupérées, ${noshow.missed} non récupérées`}>
                <div className="h-full bg-green/70" style={{ width: `${100 - noshow.rate}%` }} />
                <div className="h-full border-l-2 border-paper bg-coral" style={{ width: `${noshow.rate}%` }} />
              </div>
              <div className="mt-2 flex justify-between text-xs text-muted">
                <span className="flex items-center gap-1.5">
                  <i className="size-2 rounded-full bg-green/70" /> récupérées ({noshow.picked})
                </span>
                <span className="flex items-center gap-1.5">
                  <i className="size-2 rounded-full bg-coral" /> non récupérées ({noshow.missed})
                </span>
              </div>
              {noshow.users.length > 0 && (
                <div className="mt-6 border-t border-line pt-5">
                  <p className="mb-3 text-sm font-semibold">Citoyens qui oublient le plus</p>
                  <ul className="flex flex-col gap-2 text-sm">
                    {noshow.users.map((u) => (
                      <li key={u.name} className="flex justify-between rounded-xl bg-pale px-3 py-2">
                        {u.name}
                        <b className="tabular-nums">
                          {u.count} oubli{u.count > 1 ? "s" : ""}
                        </b>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </Section>
          </div>
        </div>
      )}
    </>
  );
}

MobiliteStats.layout = adminLayout;
