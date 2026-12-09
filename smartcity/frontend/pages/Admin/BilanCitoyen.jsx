// Bilan citoyen du mois : problèmes signalés et réparés, participation des habitants. À imprimer ou exporter.
import { Head, Link, router } from "@inertiajs/react";
import { ArrowDownRight, ArrowUpRight, ChartColumn, CircleCheck, Download, HardHat, Landmark, MessagesSquare, Printer, Timer, TriangleAlert, Users, Vote } from "lucide-react";
import { GroupedBars, HBar } from "../../components/Charts";
import AnimauxBadgesSection from "../../components/AnimauxBadgesSection";
import { adminLayout } from "../../layouts/AppShell";
import { Btn, Card, REPORT_ICONS, cn } from "../../lib/ui";

const fmt = (n) => Number(n).toLocaleString("fr-FR");
const days = (n) => (n == null ? "—" : String(n).replace(".", ","));

/** Variation vs le mois précédent. `lowerIsBetter` : pour le délai, une baisse est une bonne nouvelle. */
function Change({ value, unit = "%", lowerIsBetter = false }) {
  if (value == null) return <p className="mt-2 text-xs text-paper/40">premier mois</p>;
  if (value === 0) return <p className="mt-2 text-xs text-paper/50">stable vs mois précédent</p>;
  const up = value > 0;
  const good = lowerIsBetter ? !up : up;
  const Icon = up ? ArrowUpRight : ArrowDownRight;
  return (
    <p className={cn("mt-2 flex items-center gap-1 text-xs font-semibold", good ? "text-lime" : "text-coral")}>
      <Icon className="size-3.5" />
      {up ? "+" : ""}
      {String(value).replace(".", ",")}
      {unit} <span className="font-normal text-paper/50">vs mois précédent</span>
    </p>
  );
}

function Hero({ icon: Icon, value, unit, label, change }) {
  return (
    <div className="rounded-[1.5rem] bg-white/[0.07] p-5">
      <Icon className="size-5 text-lime" />
      <p className="mt-4 font-serif text-5xl leading-none tabular-nums">
        {value}
        {unit && <span className="ml-1 font-sans text-lg text-paper/60">{unit}</span>}
      </p>
      <p className="mt-1.5 text-sm text-paper/70">{label}</p>
      {change}
    </div>
  );
}

export default function BilanCitoyen({ month, month_label, months, totals, changes, series, categories, fastest_team, most_active, animaux_bilan, urls }) {
  const setMonth = (m) => router.get(window.location.pathname, { mois: m }, { preserveScroll: true, preserveState: true, replace: true });
  const maxCat = Math.max(1, ...categories.map((c) => c.count));
  const moisNom = month_label.split(" ")[0].toLowerCase();

  return (
    <>
      <Head title={`Bilan citoyen · ${month_label}`} />
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="mb-1.5 flex items-center gap-2 text-xs font-semibold tracking-[0.14em] text-green uppercase">
            <Landmark className="size-4" /> Smart City · Signalements
          </p>
          <h1 className="font-serif text-4xl leading-[1.05] font-medium tracking-tight sm:text-5xl">Bilan citoyen</h1>
          <p className="mt-2 text-muted">{month_label}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2 print:hidden">
          <select id="bilan-citoyen-mois" value={month} onChange={(e) => setMonth(e.target.value)} aria-label="Mois du bilan" className="cursor-pointer rounded-full border border-line bg-paper px-4 py-2.75 text-sm font-semibold outline-none focus:border-green">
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

      <section className="grain relative overflow-hidden rounded-[2rem] bg-deep p-6 text-paper [-webkit-print-color-adjust:exact] [print-color-adjust:exact] sm:p-8">
        <div aria-hidden="true" className="absolute -top-24 -right-24 size-72 rounded-full bg-green/50 blur-3xl print:hidden" />
        <div className="relative grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Hero icon={TriangleAlert} value={fmt(totals.reported)} label="problèmes signalés" change={<Change value={changes.reported} />} />
          <Hero icon={CircleCheck} value={fmt(totals.fixed)} label="problèmes réparés" change={<Change value={changes.fixed} />} />
          <Hero icon={Timer} value={days(totals.avg_days)} unit="j" label="délai moyen de réparation" change={<Change value={changes.avg_days} unit=" j" lowerIsBetter />} />
          <Hero icon={Users} value={fmt(totals.people)} label="citoyens mobilisés" change={<Change value={changes.people} />} />
        </div>
        <p className="relative mt-6 max-w-3xl font-serif text-2xl leading-snug sm:text-3xl">
          « En {moisNom}, <b className="text-lime">{fmt(totals.people)} habitants</b> se sont mobilisés : <b className="text-lime">{fmt(totals.reported)} problèmes</b> signalés, <b className="text-lime">{fmt(totals.fixed)} réparés</b>
          {totals.avg_days != null && (
            <>
              {" "}
              en <b className="text-lime">{days(totals.avg_days)} jours</b> en moyenne
            </>
          )}
          . »
        </p>
      </section>

      <div className="mt-5 grid items-start gap-5 lg:grid-cols-[1.4fr_1fr]">
        <Card className="p-6">
          <h2 className="font-serif text-2xl">Signalés et réparés par mois</h2>
          <p className="mb-5 text-sm text-muted">Sur les 6 derniers mois. Survolez une colonne pour le détail.</p>
          <GroupedBars
            data={series}
            series={[
              { key: "reported", label: "Signalés", color: "#3a7bb8" },
              { key: "fixed", label: "Réparés", color: "#087a5b" },
            ]}
            height="h-56"
            ariaLabel="Problèmes signalés et réparés par mois"
          />
        </Card>
        <Card className="p-6">
          <h2 className="font-serif text-2xl">Par catégorie</h2>
          <p className="mb-5 text-sm text-muted">Part des problèmes signalés ce mois-ci.</p>
          {categories.length === 0 ? (
            <p className="text-sm text-muted">Aucun signalement ce mois-ci.</p>
          ) : (
            <ul className="flex flex-col gap-4">
              {categories.map((c, i) => (
                <HBar key={c.value} icon={REPORT_ICONS[c.value]} label={c.label} value={c.count} display={`${c.share} %`} max={maxCat} strong={i === 0} sub={`${c.count} signalement${c.count > 1 ? "s" : ""}`} />
              ))}
            </ul>
          )}
        </Card>
      </div>

      <div className="mt-5 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-6">
          <MessagesSquare className="size-5 text-green" />
          <p className="mt-3 font-serif text-4xl tabular-nums">{fmt(totals.messages)}</p>
          <p className="text-sm text-muted">messages entre voisins dans les salons</p>
        </Card>
        <Card className="p-6">
          <Vote className="size-5 text-green" />
          <p className="mt-3 font-serif text-4xl tabular-nums">{fmt(totals.votes)}</p>
          <p className="text-sm text-muted">
            votes sur {totals.polls} sondage{totals.polls > 1 ? "s" : ""}
          </p>
        </Card>
        <Card className="p-6">
          <Users className="size-5 text-green" />
          <p className="mt-3 font-serif text-3xl leading-tight">{most_active ? most_active.name : "—"}</p>
          <p className="text-sm text-muted">quartier le plus actif{most_active && ` · ${most_active.count} signalements et messages`}</p>
        </Card>
        <Card className="p-6">
          <HardHat className="size-5 text-green" />
          <p className="mt-3 font-serif text-3xl leading-tight">{fastest_team ? fastest_team.name : "—"}</p>
          <p className="text-sm text-muted">équipe la plus rapide{fastest_team && ` · ${days(fastest_team.avg_days)} j en moyenne`}</p>
        </Card>
      </div>

      <section className="mt-5 rounded-[1.5rem] border border-dashed border-line p-5 text-sm text-muted">
        <h2 className="mb-2 font-semibold text-ink">Comment sont calculés ces chiffres</h2>
        <ul className="list-disc space-y-1 pl-5">
          <li>Délai de réparation : du jour du signalement au jour où il passe « Résolu ». Un problème est compté dans le mois où il a été réparé.</li>
          <li>Citoyens mobilisés : habitants qui ont signalé un problème, écrit dans un salon ou voté à un sondage ce mois-ci (chacun compté une fois).</li>
        </ul>
        <p className="mt-3 print:hidden">
          Pour le détail (catégories, quartiers, équipes, heures), voir les{" "}
          <Link href={urls.stats} className="inline-flex items-center gap-1 font-semibold text-green underline-offset-2 hover:underline">
            <ChartColumn className="size-3.5" /> statistiques
          </Link>
          .
        </p>
      </section>

      {animaux_bilan && <AnimauxBadgesSection bilan={animaux_bilan} />}
    </>
  );
}

BilanCitoyen.layout = adminLayout;
