import { Head, Link } from "@inertiajs/react";
import { ArrowLeft, Award, CalendarDays, ShoppingBasket, Star } from "lucide-react";
import { appLayout } from "../../layouts/AppShell";
import { Avatar, Badge, Card, EmptyState, MARKET_ICONS, STATUS_TONE, cn, fmtDate } from "../../lib/ui";

export default function VendeurProfil({ vendeur, produits, avis }) {
  const initials = (vendeur.name || "?")
    .split(" ")
    .slice(0, 2)
    .map((p) => p[0])
    .join("")
    .toUpperCase();

  return (
    <>
      <Head title={`Vendeur · ${vendeur.name}`} />
      <Link href="/marketplace/" className="mb-5 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-muted hover:bg-mint hover:text-ink">
        <ArrowLeft className="size-4" /> Marché local
      </Link>

      {/* En-tête vendeur */}
      <section className="grain relative mb-6 overflow-hidden rounded-[2rem] bg-deep p-7 text-paper sm:p-9">
        <div aria-hidden="true" className="absolute -top-24 -right-16 size-72 rounded-full bg-green/40 blur-3xl" />
        <div className="relative flex flex-wrap items-center gap-6">
          <Avatar initials={initials} className="size-20 font-serif text-3xl" />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-xs font-semibold tracking-[0.14em] text-lime uppercase">Profil vendeur</p>
              {vendeur.vendeur_confiance && (
                <Badge tone="lime" className="bg-lime text-deep">
                  <Award className="size-3.5" /> Vendeur de confiance
                </Badge>
              )}
            </div>
            <h1 className="mt-1 font-serif text-3xl font-medium sm:text-4xl">{vendeur.name}</h1>
            <div className="mt-3 flex flex-wrap items-center gap-4 text-sm text-paper/75">
              <span className="flex items-center gap-1.5">
                <Star className="size-4 fill-amber-400 text-amber-400" />
                {vendeur.note_moyenne != null ? `${vendeur.note_moyenne} / 5` : "Aucune note"}
                <span className="text-paper/50">({vendeur.nb_avis} avis)</span>
              </span>
              <span>{vendeur.nb_ventes_remises} vente(s) remise(s)</span>
              <span className="flex items-center gap-1.5">
                <CalendarDays className="size-4" /> Membre depuis le {fmtDate(vendeur.date_joined)}
              </span>
            </div>
          </div>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        {/* Produits du vendeur */}
        <div>
          <h2 className="mb-4 font-serif text-2xl font-medium">Produits publiés ({produits.length})</h2>
          {produits.length === 0 ? (
            <EmptyState icon={ShoppingBasket} title="Aucun produit actif" text="Ce vendeur n'a pas d'annonce active actuellement." />
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              {produits.map((p) => {
                const Icon = MARKET_ICONS[p.category] || ShoppingBasket;
                return (
                  <Card key={p.id} className="overflow-hidden">
                    <div className="relative aspect-[16/9] bg-mint">
                      {p.image ? (
                        <img src={p.image} alt="" className="size-full object-cover" />
                      ) : (
                        <div className="grid size-full place-items-center text-green">
                          <Icon className="size-10 opacity-50" />
                        </div>
                      )}
                      <div className="absolute top-3 left-3 flex gap-1.5">
                        <Badge tone={STATUS_TONE[p.status]} dot>{p.status_label}</Badge>
                      </div>
                      <div className="absolute right-3 bottom-3 rounded-full bg-deep px-3 py-1 text-xs font-bold text-lime">
                        {Number(p.price).toLocaleString("fr-FR", { minimumFractionDigits: 2 })} DT
                      </div>
                    </div>
                    <div className="p-4">
                      <Link href={p.url} className="font-serif text-xl font-medium hover:underline">{p.title}</Link>
                      <p className="mt-1 line-clamp-2 text-xs text-muted">{p.description}</p>
                    </div>
                  </Card>
                );
              })}
            </div>
          )}
        </div>

        {/* Avis reçus */}
        <div>
          <h2 className="mb-4 font-serif text-2xl font-medium">Avis des acheteurs ({avis.length})</h2>
          {avis.length === 0 ? (
            <EmptyState icon={Star} title="Aucun avis pour le moment" text="Les avis apparaissent après la remise des commandes." />
          ) : (
            <div className="flex flex-col gap-3">
              {avis.map((a) => (
                <Card key={a.id} className="p-4">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold">{a.auteur}</span>
                    <span className="flex items-center gap-0.5">
                      {[1, 2, 3, 4, 5].map((i) => (
                        <Star key={i} className={cn("size-3.5", i <= a.note ? "fill-amber-400 text-amber-400" : "text-muted/30")} />
                      ))}
                    </span>
                  </div>
                  {a.commentaire && <p className="mt-2 text-sm text-ink/85">{a.commentaire}</p>}
                  <p className="mt-2 text-[11px] text-muted">{fmtDate(a.date)}</p>
                </Card>
              ))}
            </div>
          )}
        </div>
      </div>
    </>
  );
}

VendeurProfil.layout = appLayout;
