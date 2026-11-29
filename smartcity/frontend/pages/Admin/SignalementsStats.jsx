// Statistiques des signalements : volume, rapidité de réparation, catégories, quartiers, équipes.
import { Head, Link, router } from "@inertiajs/react";
import { AlarmClock, ArrowLeft, ChartColumn, CircleCheck, Flame, Inbox, Landmark, ThumbsUp, Timer } from "lucide-react";
import { GroupedBars, HBar, Heatmap } from "../../components/Charts";
import { adminLayout } from "../../layouts/AppShell";
import { Card, Chips, PageHeader, REPORT_ICONS, STATUS_TONE, Badge, cn } from "../../lib/ui";

const RECEIVED = "#3a7bb8";
const FIXED = "#087a5b";
const days = (n) => (n == null ? "—" : `${String(n).replace(".", ",")} j`);

function Tile({ icon: Icon, value, label, tone, dark }) {
  return (
    <div className={cn("rounded-[1.5rem] p-5", dark ? "grain relative overflow-hidden bg-deep text-paper" : "border border-line bg-paper")}>
      <span className={cn("grid size-10 place-items-center rounded-2xl", dark ? "bg-lime text-deep" : tone === "hot" ? "bg-coral/15 text-[#b4532f]" : "bg-mint text-green")}>
        <Icon className="size-5" />
      </span>
      <p className={cn("mt-4 font-serif text-4xl leading-none tabular-nums", tone === "hot" && "text-[#b4532f]")}>{value}</p>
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

export default function SignalementsStats({ period, periods, kpis, timeline, heatmap, days: dayNames, categories, districts, teams, objective_days, top_supported, urls }) {
  const setPeriod = (p) => router.get(window.location.pathname, { periode: p }, { preserveScroll: true, preserveState: true, replace: true });
  const maxCat = Math.max(1, ...categories.map((c) => c.count));

  return (
    <>
      <Head title="Statistiques des signalements" />
      <Link href={urls.back} className="mb-5 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-muted hover:bg-mint hover:text-ink">
        <ArrowLeft className="size-4" /> Signalements
      </Link>
      <PageHeader eyebrow="Gestion" title="Statistiques" subtitle="Combien de problèmes arrivent, à quelle vitesse ils sont réparés, où et par qui." icon={ChartColumn}>
        <Link href={urls.bilan} className="inline-flex items-center gap-2 rounded-full border border-line bg-paper px-5 py-2.75 text-sm font-semibold hover:border-ink/30">
          <Landmark className="size-4 text-green" /> Bilan citoyen
        </Link>
      </PageHeader>

      <div className="mb-6">
        <Chips options={periods} value={period} onChange={setPeriod} />
      </div>

      <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <Tile icon={Inbox} value={kpis.received} label="signalements reçus" dark />
        <Tile icon={CircleCheck} value={kpis.fixed} label="réparés" />
        <Tile icon={ChartColumn} value={`${kpis.rate} %`} label="taux de résolution" />
        <Tile icon={Timer} value={days(kpis.avg_days)} label="délai moyen de réparation" />
        <Tile icon={AlarmClock} value={kpis.late} label={`ouverts depuis plus de ${objective_days} j`} tone={kpis.late ? "hot" : null} />
        <Tile icon={Flame} value={kpis.urgent_open} label="urgents non réparés" tone={kpis.urgent_open ? "hot" : null} />
      </div>

      <div className="flex flex-col gap-5">
        <div className="grid items-start gap-5 xl:grid-cols-[1.2fr_1fr]">
          <Section title="Reçus et réparés" hint="Si les barres vertes suivent les bleues, la ville suit le rythme.">
            <GroupedBars
              data={timeline}
              series={[
                { key: "received", label: "Reçus", color: RECEIVED },
                { key: "fixed", label: "Réparés", color: FIXED },
              ]}
              ariaLabel="Signalements reçus et réparés"
            />
          </Section>
          <Section title="Par catégorie" hint="Nombre de signalements, et délai moyen de réparation.">
            <ul className="flex flex-col gap-4">
              {categories.map((c, i) => (
                <HBar key={c.value} icon={REPORT_ICONS[c.value]} label={c.label} value={c.count} max={maxCat} strong={i === 0} sub={`${c.fixed} réparés · délai moyen ${days(c.avg_days)}`} />
              ))}
            </ul>
          </Section>
        </div>

        <Section title="Quand les citoyens signalent" hint="Plus la case est foncée, plus il y a de signalements à ce moment-là.">
          <Heatmap data={heatmap} days={dayNames} />
        </Section>

        <div className="grid items-start gap-5 xl:grid-cols-2">
          <Section title="Par quartier" hint="Les quartiers avec le plus de problèmes ouverts d'abord.">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-line text-left text-xs text-muted">
                    <th className="py-2 font-semibold">Quartier</th>
                    <th className="py-2 text-right font-semibold">Ouverts</th>
                    <th className="py-2 text-right font-semibold">Réparés</th>
                    <th className="py-2 text-right font-semibold">Délai moyen</th>
                  </tr>
                </thead>
                <tbody className="tabular-nums">
                  {districts.map((d) => (
                    <tr key={d.name} className="border-b border-line/60 last:border-0">
                      <td className="py-2.5 font-medium">{d.name}</td>
                      <td className={cn("py-2.5 text-right font-semibold", d.open > 2 && "text-[#b4532f]")}>{d.open}</td>
                      <td className="py-2.5 text-right">{d.fixed}</td>
                      <td className="py-2.5 text-right">{days(d.avg_days)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Section>

          <Section title="Par équipe" hint={`« Dans les délais » = réparé en ${objective_days} jours ou moins.`}>
            <ul className="flex flex-col gap-4">
              {teams.map((t) => (
                <li key={t.name}>
                  <div className="flex items-baseline justify-between gap-3 text-sm">
                    <span className="font-medium">{t.name}</span>
                    <span className={cn("font-semibold tabular-nums", t.on_time < 50 ? "text-[#b4532f]" : "text-green")}>{t.on_time} % dans les délais</span>
                  </div>
                  <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-ink/5">
                    <div className={cn("h-full rounded-full", t.on_time < 50 ? "bg-coral" : "bg-green/70")} style={{ width: `${Math.max(2, t.on_time)}%` }} />
                  </div>
                  <p className="mt-1 text-xs text-muted">
                    {t.active} en cours · {t.fixed} réparés · délai moyen {days(t.avg_days)}
                  </p>
                </li>
              ))}
            </ul>
          </Section>
        </div>

        {top_supported.length > 0 && (
          <Section title="Les plus soutenus" hint="Les problèmes qui gênent le plus d'habitants (« Moi aussi »).">
            <ol className="flex flex-col gap-2">
              {top_supported.map((t, i) => (
                <li key={`${t.url}`}>
                  <Link href={t.url} className="flex items-center gap-3 rounded-2xl bg-pale px-4 py-3 hover:bg-mint/60">
                    <b className="w-5 text-muted tabular-nums">{i + 1}.</b>
                    <span className="min-w-0 flex-1 truncate font-medium">
                      {t.title}
                      {t.district && <span className="font-normal text-muted"> · {t.district}</span>}
                    </span>
                    <Badge tone={STATUS_TONE[t.status]} dot>
                      {t.status_label}
                    </Badge>
                    <span className="flex items-center gap-1 text-sm font-semibold tabular-nums">
                      <ThumbsUp className="size-3.5 text-green" /> {t.supports}
                    </span>
                  </Link>
                </li>
              ))}
            </ol>
          </Section>
        )}
      </div>
    </>
  );
}

SignalementsStats.layout = adminLayout;
