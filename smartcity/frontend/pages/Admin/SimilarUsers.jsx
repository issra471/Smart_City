import { Head, Link, router } from "@inertiajs/react";
import { Lightbulb, UserRound, UsersRound } from "lucide-react";
import { GroupedBars, Tip } from "../../components/Charts";
import { adminLayout } from "../../layouts/AppShell";
import { Btn, Card, EmptyState, PageHeader, cn } from "../../lib/ui";

const CITOYEN = "#3a7bb8";
const VOISINS = "#087a5b";
const km = (d) => d.toLocaleString("fr-FR", { maximumFractionDigits: 2 });

/** Cible : le citoyen au centre, chaque voisin placé à sa vraie distance KNN. L'angle ne sert qu'à écarter les points. */
function Target({ citoyen, voisins, suivants }) {
  const max = Math.max(...[...voisins, ...suivants].map((v) => v.distance), 0.01);
  const radius = (d) => 20 + (d / max) * 24; // en % du carré ; 20 % : place du point central et des noms
  const place = (d, deg) => ({ left: `${50 + radius(d) * Math.cos((deg * Math.PI) / 180)}%`, top: `${50 + radius(d) * Math.sin((deg * Math.PI) / 180)}%` });
  const limite = radius(voisins.at(-1).distance);
  const angle = (i) => -90 + (i * 360) / voisins.length;

  return (
    <figure>
      <div className="relative mx-auto aspect-square w-full max-w-[520px]" role="group" aria-label={`${citoyen.name} au centre, entouré de ses ${voisins.length} plus proches voisins`}>
        <i aria-hidden="true" className="absolute top-1/2 left-1/2 -translate-1/2 rounded-full border border-line" style={{ width: "88%", height: "88%" }} />
        <i aria-hidden="true" className="absolute top-1/2 left-1/2 -translate-1/2 rounded-full border-2 border-dashed border-green/50 bg-mint/40" style={{ width: `${limite * 2}%`, height: `${limite * 2}%` }} />
        <svg aria-hidden="true" viewBox="0 0 100 100" className="absolute inset-0 size-full">
          {voisins.map((v, i) => {
            const a = (angle(i) * Math.PI) / 180;
            return <line key={v.id} x1="50" y1="50" x2={50 + radius(v.distance) * Math.cos(a)} y2={50 + radius(v.distance) * Math.sin(a)} stroke={VOISINS} strokeOpacity="0.45" strokeWidth="2" vectorEffect="non-scaling-stroke" />;
          })}
        </svg>

        {suivants.map((v, i) => (
          <Link key={v.id} href={v.similaires_url} aria-label={`${v.name}, distance ${km(v.distance)}`} className="group absolute grid size-7 -translate-1/2 place-items-center outline-none hover:z-20 focus-visible:z-20" style={place(v.distance, angle(i / 2) + 36 + (i % 2) * 14)}>
            <i className="size-2.5 rounded-full bg-muted/50 ring-2 ring-paper group-hover:bg-muted" />
            <Tip><b>{v.name}</b> · distance {km(v.distance)}</Tip>
          </Link>
        ))}
        {voisins.map((v, i) => (
          <Link key={v.id} href={v.similaires_url} className="group absolute z-10 -translate-1/2 outline-none hover:z-20 focus-visible:z-20" style={place(v.distance, angle(i))}>
            <i className="mx-auto grid size-7 place-items-center rounded-full text-[11px] font-bold text-paper not-italic ring-2 ring-paper transition-transform group-hover:scale-110 group-focus-visible:ring-ink" style={{ background: VOISINS }}>{i + 1}</i>
            <span className="absolute top-full left-1/2 hidden sm:block mt-0.5 -translate-x-1/2 rounded bg-paper/85 px-1 text-[11px] font-semibold whitespace-nowrap">{v.name}</span>
            <Tip>Distance {km(v.distance)} · cliquer pour le mettre au centre</Tip>
          </Link>
        ))}
        <div className="absolute top-1/2 left-1/2 z-10 -translate-1/2">
          <i className="mx-auto grid size-10 place-items-center rounded-full text-paper ring-4 ring-paper" style={{ background: CITOYEN }}><UserRound className="size-5" /></i>
        </div>
      </div>
      <figcaption className="mt-3 flex flex-wrap justify-center gap-x-5 gap-y-1.5 text-xs text-muted">
        <span className="flex items-center gap-1.5"><i className="size-2.5 rounded-full" style={{ background: CITOYEN }} /> {citoyen.name}</span>
        <span className="flex items-center gap-1.5"><i className="size-2.5 rounded-full" style={{ background: VOISINS }} /> {voisins.length} plus proches voisins</span>
        <span className="flex items-center gap-1.5"><i className="size-2.5 rounded-full bg-muted/50" /> Citoyens suivants</span>
      </figcaption>
    </figure>
  );
}

export default function SimilarUsers({ citoyens, citoyen, voisins, suivants, comparaison, suggestions }) {
  const choisir = (id) => router.get(window.location.pathname, { citoyen: id }, { preserveScroll: true });

  return (
    <>
      <Head title="Citoyens similaires" />
      <PageHeader eyebrow="Gestion" title="Citoyens similaires" subtitle="Notre modèle KNN cherche les 5 citoyens dont l'activité des 90 derniers jours ressemble le plus à celle du citoyen choisi." icon={UsersRound} />

      {!citoyen ? (
        <EmptyState icon={UsersRound} title="Aucun citoyen" text="La comparaison apparaîtra dès que des citoyens seront inscrits." />
      ) : (
        <>
          <div className="mb-6 flex flex-wrap items-end gap-3">
            <label className="min-w-0 flex-1 text-sm font-semibold sm:max-w-md">
              Citoyen à comparer
              <select value={citoyen.id} onChange={(e) => choisir(e.target.value)} className="mt-2 w-full cursor-pointer rounded-2xl border border-line bg-paper px-4 py-3 text-[15px] font-normal outline-none focus:border-green focus:ring-4 focus:ring-green/10">
                {citoyens.map((c) => (
                  <option key={c.id} value={c.id}>{c.name} (@{c.username})</option>
                ))}
              </select>
            </label>
            <Btn href={citoyen.url} variant="ghost">Voir sa fiche</Btn>
          </div>

          {voisins.length === 0 ? (
            <EmptyState icon={UsersRound} title="Comparaison impossible" text="Ce citoyen n'a fait aucune action depuis 90 jours (trajet, signalement, message, marché), ou la base contient trop peu de citoyens." />
          ) : (
            <div className="grid items-start gap-5 xl:grid-cols-2">
              <Card className="p-6">
                <h2 className="font-serif text-2xl">Ses plus proches voisins</h2>
                <p className="mt-0.5 mb-5 text-sm text-muted">Plus un point est près du centre, plus il se ressemble. Cliquez sur un point pour le mettre au centre.</p>
                <Target citoyen={citoyen} voisins={voisins} suivants={suivants} />
              </Card>

              <div className="flex min-w-0 flex-col gap-5">
                <Card className="p-6">
                  <h2 className="font-serif text-2xl">Pourquoi ils se ressemblent</h2>
                  <p className="mt-0.5 mb-5 text-sm text-muted">Nombre d'actions sur 90 jours.</p>
                  <GroupedBars data={comparaison} series={[{ key: "citoyen", label: citoyen.name, color: CITOYEN }, { key: "voisins", label: "Moyenne des voisins", color: VOISINS }]} ariaLabel="Activité du citoyen et moyenne de ses voisins" />
                </Card>

                <Card className="p-6">
                  <h2 className="flex items-center gap-2 font-serif text-2xl"><Lightbulb className="size-5 text-green" /> Services à lui proposer</h2>
                  {suggestions.length === 0 ? (
                    <p className="mt-2 text-sm text-muted">Rien à proposer : il utilise déjà les services appréciés par la majorité de ses voisins.</p>
                  ) : (
                    <ul className="mt-4 flex flex-col gap-2 text-sm">
                      {suggestions.map((s) => (
                        <li key={s.label} className="rounded-2xl bg-pale px-4 py-3"><b className="font-semibold">{s.label}</b> : utilisé par {s.nombre} de ses {voisins.length} voisins, jamais par lui.</li>
                      ))}
                    </ul>
                  )}
                </Card>

                <Card className="p-6">
                  <h2 className="font-serif text-2xl">Détail des voisins</h2>
                  <div className="mt-4 overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead>
                        <tr className="border-b border-line text-xs text-muted">
                          <th className="py-2 pr-3 font-semibold">Citoyen</th>
                          <th className="px-2 py-2 text-right font-semibold">Distance</th>
                          {comparaison.map((c) => <th key={c.label} className="px-2 py-2 text-right font-semibold">{c.label}</th>)}
                        </tr>
                      </thead>
                      <tbody>
                        {[{ ...citoyen, distance: null }, ...voisins].map((v, i) => (
                          <tr key={v.id} className={cn("border-b border-line/60 last:border-0", i === 0 && "bg-pale font-semibold")}>
                            <td className="py-2 pr-3 whitespace-nowrap"><Link href={v.url} className="hover:underline">{i > 0 && `${i}. `}{v.name}</Link></td>
                            <td className="px-2 py-2 text-right tabular-nums">{v.distance == null ? "–" : km(v.distance)}</td>
                            {v.activite.map((n, j) => <td key={j} className="px-2 py-2 text-right tabular-nums">{n}</td>)}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              </div>
            </div>
          )}
        </>
      )}
    </>
  );
}

SimilarUsers.layout = adminLayout;
