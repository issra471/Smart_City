import { Head, Link } from "@inertiajs/react";
import { Award, BarChart3, Download, Leaf, ShoppingBasket, Star, TrendingUp } from "lucide-react";
import { adminLayout } from "../../layouts/AppShell";
import { Badge, Btn, Card, EmptyState, PageHeader } from "../../lib/ui";

export default function MarketplaceStats({
  resume,
  par_categorie,
  ventes_par_mois,
  top_vendeurs,
  export_produits_url,
  export_commandes_url,
}) {
  const maxCat = Math.max(1, ...par_categorie.map((c) => c.count));
  const maxMonth = Math.max(1, ...ventes_par_mois.map((m) => m.count));

  return (
    <>
      <Head title="Statistiques Marketplace" />
      <PageHeader
        eyebrow="Administration · Marché local"
        title="Statistiques Marketplace"
        subtitle="Indicateurs d'activité du marché local, produits bio et performance des vendeurs."
        icon={BarChart3}
      >
        <Btn href={export_produits_url} external variant="soft" size="sm" icon={Download}>Export produits CSV</Btn>
        <Btn href={export_commandes_url} external variant="soft" size="sm" icon={Download}>Export commandes CSV</Btn>
      </PageHeader>

      {/* Chiffres clés */}
      <div className="grain relative mb-6 grid gap-px overflow-hidden rounded-[1.75rem] bg-deep text-paper sm:grid-cols-3">
        <div className="px-6 py-5">
          <p className="font-serif text-4xl leading-none font-medium text-lime">{resume.total_produits}</p>
          <p className="mt-1.5 text-sm text-paper/65">produits publiés</p>
        </div>
        <div className="px-6 py-5">
          <p className="font-serif text-4xl leading-none font-medium text-lime">{resume.total_ventes_remises}</p>
          <p className="mt-1.5 text-sm text-paper/65">ventes remises</p>
        </div>
        <div className="px-6 py-5">
          <p className="flex items-center gap-2 font-serif text-4xl leading-none font-medium text-lime">
            <Leaf className="size-7" /> {resume.bio_pct}%
          </p>
          <p className="mt-1.5 text-sm text-paper/65">
            produits bio ({resume.bio_count} / {resume.total_produits})
          </p>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Produits par catégorie */}
        <Card className="p-6">
          <div className="mb-4 flex items-center gap-2">
            <ShoppingBasket className="size-5 text-green" />
            <h2 className="font-serif text-2xl font-medium">Produits par catégorie</h2>
          </div>
          <div className="flex flex-col gap-3">
            {par_categorie.map((c) => (
              <div key={c.categorie}>
                <div className="mb-1 flex items-center justify-between text-sm">
                  <span className="font-medium">{c.label}</span>
                  <span className="font-semibold text-green">{c.count}</span>
                </div>
                <div className="h-3 overflow-hidden rounded-full bg-pale">
                  <div
                    className="h-full rounded-full bg-green transition-all"
                    style={{ width: `${Math.round((c.count / maxCat) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </Card>

        {/* Ventes par mois (commandes Remise) */}
        <Card className="p-6">
          <div className="mb-4 flex items-center gap-2">
            <TrendingUp className="size-5 text-green" />
            <h2 className="font-serif text-2xl font-medium">Ventes par mois (Remises)</h2>
          </div>
          {ventes_par_mois.length === 0 ? (
            <EmptyState icon={TrendingUp} title="Aucune vente remise" text="Les ventes mensuelles apparaîtront dès qu'une commande sera marquée remise." />
          ) : (
            <div className="flex flex-col gap-3">
              {ventes_par_mois.map((m) => (
                <div key={m.mois}>
                  <div className="mb-1 flex items-center justify-between text-sm">
                    <span className="font-medium">{m.label}</span>
                    <span className="font-semibold text-green">
                      {m.count} vente(s) · {m.ca.toLocaleString("fr-FR", { minimumFractionDigits: 2 })} DT
                    </span>
                  </div>
                  <div className="h-3 overflow-hidden rounded-full bg-pale">
                    <div
                      className="h-full rounded-full bg-lime transition-all"
                      style={{ width: `${Math.round((m.count / maxMonth) * 100)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      {/* Top vendeurs */}
      <Card className="mt-6 p-6">
        <div className="mb-4 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Award className="size-5 text-green" />
            <h2 className="font-serif text-2xl font-medium">Top vendeurs (par ventes remises)</h2>
          </div>
          <span className="text-xs text-muted">Part bio : {resume.bio_pct}%</span>
        </div>
        {top_vendeurs.length === 0 ? (
          <EmptyState icon={Award} title="Aucun vendeur classé" text="Le classement se remplit avec les commandes remises." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-line text-xs font-semibold text-muted uppercase">
                  <th className="px-3 py-2.5">Vendeur</th>
                  <th className="px-3 py-2.5">Ventes remises</th>
                  <th className="px-3 py-2.5">Chiffre d'affaires</th>
                  <th className="px-3 py-2.5">Note</th>
                </tr>
              </thead>
              <tbody>
                {top_vendeurs.map((v) => (
                  <tr key={v.id} className="border-b border-line last:border-0">
                    <td className="px-3 py-3">
                      <div className="flex items-center gap-2">
                        <Link href={v.url} className="font-medium hover:underline">{v.nom}</Link>
                        {v.vendeur_confiance && (
                          <Badge tone="lime"><Award className="size-3" /> Confiance</Badge>
                        )}
                      </div>
                    </td>
                    <td className="px-3 py-3 font-semibold">{v.nb_ventes}</td>
                    <td className="px-3 py-3">{v.ca.toLocaleString("fr-FR", { minimumFractionDigits: 2 })} DT</td>
                    <td className="px-3 py-3">
                      {v.note_moyenne != null ? (
                        <span className="inline-flex items-center gap-1 font-medium">
                          <Star className="size-3.5 fill-amber-400 text-amber-400" /> {v.note_moyenne} / 5
                        </span>
                      ) : (
                        <span className="text-xs text-muted">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}

MarketplaceStats.layout = adminLayout;
