// Bilan écologique de la mobilité, mois par mois : à imprimer ou exporter pour le conseil municipal.
import { Head, Link, router } from "@inertiajs/react";
import { ArrowDownRight, ArrowUpRight, ChartColumn, Download, Fuel, Leaf, MapPin, Printer, Route, Trees, Users } from "lucide-react";
import { Bars, HBar } from "../../components/Charts";
import { adminLayout } from "../../layouts/AppShell";
import { Btn, Card, STATION_ICONS, cn } from "../../lib/ui";

const fmt = (n) => Number(n).toLocaleString("fr-FR");

function Change({ value, unit = "%", suffix = "vs mois précédent" }) {
  if (value == null) return <p className="mt-2 text-xs text-paper/40">premier mois</p>;
  const up = value >= 0;
  const Icon = up ? ArrowUpRight : ArrowDownRight;
  return (
    <p className={cn("mt-2 flex items-center gap-1 text-xs font-semibold", up ? "text-lime" : "text-coral")}>
      <Icon className="size-3.5" />
      {up ? "+" : ""}
      {fmt(value)}
      {unit} <span className="font-normal text-paper/50">{suffix}</span>
    </p>
  );
}

function Hero({ icon: Icon, value, unit, label, change }) {
  return (
    <div className="rounded-[1.5rem] bg-white/[0.07] p-5">
      <Icon className="size-5 text-lime" />
      <p className="mt-4 font-serif text-5xl leading-none tabular-nums">
        {value}
        <span className="ml-1 font-sans text-lg text-paper/60">{unit}</span>
      </p>
      <p className="mt-1.5 text-sm text-paper/70">{label}</p>
      {change}
    </div>
  );
}

export default function Bilan({ month, month_label, months, totals, changes, series, modes, green_station, assumptions, urls }) {
  const setMonth = (m) => router.get(window.location.pathname, { mois: m }, { preserveScroll: true, preserveState: true, replace: true });
  const selected = series.findIndex((s) => s.key === month);
  const maxMode = Math.max(1, ...modes.map((m) => m.km));
  const trees = String(totals.trees).replace(".", ",");

  return (
    <>
      <Head title={`Bilan mobilité verte · ${month_label}`} />
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="mb-1.5 flex items-center gap-2 text-xs font-semibold tracking-[0.14em] text-green uppercase">
            <Leaf className="size-4" /> Smart City · Mobilité
          </p>
          <h1 className="font-serif text-4xl leading-[1.05] font-medium tracking-tight sm:text-5xl">Bilan mobilité verte</h1>
          <p className="mt-2 text-muted">{month_label}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2 print:hidden">
          <select
            id="bilan-mois"
            value={month}
            onChange={(e) => setMonth(e.target.value)}
            aria-label="Mois du bilan"
            className="cursor-pointer rounded-full border border-line bg-paper px-4 py-2.75 text-sm font-semibold outline-none focus:border-green"
          >
            {months.map((m) => (
              <option key={m.value} value={m.value}>
                {m.label}
              </option>
            ))}
          </select>
          <Btn variant="ghost" icon={Printer} onClick={() => window.print()}>
            Imprimer
          </Btn>
          <Btn href={urls.export} external download icon={Download}>
            Exporter CSV
          </Btn>
        </div>
      </header>

      {/* Les grands chiffres */}
      <section className="grain relative overflow-hidden rounded-[2rem] bg-deep p-6 text-paper [-webkit-print-color-adjust:exact] [print-color-adjust:exact] sm:p-8">
        <div aria-hidden="true" className="absolute -top-24 -right-24 size-72 rounded-full bg-green/50 blur-3xl print:hidden" />
        <div className="relative grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Hero icon={Route} value={fmt(totals.km)} unit="km" label="parcourus en mobilité verte" change={<Change value={changes.km} />} />
          <Hero icon={Leaf} value={fmt(totals.co2)} unit="kg" label="de CO₂ évités" change={<Change value={changes.co2} />} />
          <Hero icon={Fuel} value={fmt(totals.fuel)} unit="L" label="d'essence économisés" />
          <Hero icon={Trees} value={trees} unit="" label="arbres équivalents (1 an)" />
        </div>
        <p className="relative mt-6 max-w-3xl font-serif text-2xl leading-snug sm:text-3xl">
          « En {month_label.split(" ")[0].toLowerCase()}, les habitants ont parcouru <b className="text-lime">{fmt(totals.km)} km</b> en mobilité verte et évité <b className="text-lime">{fmt(totals.co2)} kg de CO₂</b>, autant que ce qu'absorbent{" "}
          <b className="text-lime">{trees} arbres</b> en un an. »
        </p>
      </section>

      <div className="mt-5 grid items-start gap-5 lg:grid-cols-[1.4fr_1fr]">
        <Card className="p-6">
          <h2 className="font-serif text-2xl">CO₂ évité par mois</h2>
          <p className="mb-5 text-sm text-muted">En kg, sur les 6 derniers mois. Survolez une barre pour le détail.</p>
          <Bars
            values={series.map((s) => s.co2)}
            labels={series.map((s) => s.label)}
            tips={series.map((s) => `${s.label} : ${fmt(s.co2)} kg CO₂ · ${fmt(s.km)} km · ${s.trips} trajets`)}
            highlight={selected}
            height="h-56"
            ariaLabel="CO₂ évité par mois sur les 6 derniers mois"
          />
          <table className="sr-only">
            <caption>CO₂ évité et km parcourus par mois</caption>
            <thead>
              <tr>
                <th>Mois</th>
                <th>CO₂ évité (kg)</th>
                <th>Km</th>
                <th>Trajets</th>
              </tr>
            </thead>
            <tbody>
              {series.map((s) => (
                <tr key={s.key}>
                  <td>{s.label}</td>
                  <td>{s.co2}</td>
                  <td>{s.km}</td>
                  <td>{s.trips}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>

        <Card className="p-6">
          <h2 className="font-serif text-2xl">Répartition par véhicule</h2>
          <p className="mb-5 text-sm text-muted">Part des km parcourus.</p>
          {modes.length === 0 ? (
            <p className="text-sm text-muted">Aucun trajet terminé ce mois-ci.</p>
          ) : (
            <ul className="flex flex-col gap-4">
              {modes.map((m, i) => (
                <HBar key={m.type} icon={STATION_ICONS[m.type]} label={m.label} value={m.km} display={`${m.share} %`} max={maxMode} strong={i === 0} sub={`${fmt(m.km)} km`} />
              ))}
            </ul>
          )}
        </Card>
      </div>

      <div className="mt-5 grid gap-5 sm:grid-cols-3">
        <Card className="p-6">
          <Users className="size-5 text-green" />
          <p className="mt-3 font-serif text-4xl tabular-nums">{totals.citizens}</p>
          <p className="text-sm text-muted">citoyens actifs (au moins un trajet)</p>
          {changes.citizens != null && (
            <p className={cn("mt-1 text-xs font-semibold", changes.citizens >= 0 ? "text-green" : "text-[#b4532f]")}>
              {changes.citizens >= 0 ? "+" : ""}
              {changes.citizens} par rapport au mois précédent
            </p>
          )}
        </Card>
        <Card className="p-6">
          <ChartColumn className="size-5 text-green" />
          <p className="mt-3 font-serif text-4xl tabular-nums">{fmt(totals.trips)}</p>
          <p className="text-sm text-muted">trajets terminés</p>
          {changes.trips != null && (
            <p className={cn("mt-1 text-xs font-semibold", changes.trips >= 0 ? "text-green" : "text-[#b4532f]")}>
              {changes.trips >= 0 ? "+" : ""}
              {changes.trips} % par rapport au mois précédent
            </p>
          )}
        </Card>
        <Card className="p-6">
          <MapPin className="size-5 text-green" />
          <p className="mt-3 font-serif text-3xl leading-tight">{green_station ? green_station.name : "—"}</p>
          <p className="text-sm text-muted">station la plus verte{green_station && ` · ${fmt(green_station.km)} km au départ`}</p>
        </Card>
      </div>

      <section className="mt-5 rounded-[1.5rem] border border-dashed border-line p-5 text-sm text-muted">
        <h2 className="mb-2 font-semibold text-ink">Hypothèses de calcul</h2>
        <ul className="list-disc space-y-1 pl-5">
          {assumptions.map((a) => (
            <li key={a}>{a}</li>
          ))}
        </ul>
        <p className="mt-3 print:hidden">
          Pour le détail de l'usage (heures de pointe, pannes…), voir les{" "}
          <Link href={urls.stats} className="font-semibold text-green underline-offset-2 hover:underline">
            statistiques
          </Link>
          .
        </p>
      </section>
    </>
  );
}

Bilan.layout = adminLayout;
