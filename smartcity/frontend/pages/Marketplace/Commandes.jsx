import { useMemo, useState } from "react";
import { Head, Link, router, usePage } from "@inertiajs/react";
import { ArrowDownUp, MapPin, Package, ReceiptText, Star, Store, Truck, XCircle } from "lucide-react";
import { appLayout } from "../../layouts/AppShell";
import { Badge, Btn, Card, Chips, EmptyState, PageHeader, STATUS_TONE, cn, fmtDateTime } from "../../lib/ui";

function CommandeCard({ c }) {
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [showReview, setShowReview] = useState(false);
  const [note, setNote] = useState(5);
  const [commentaire, setCommentaire] = useState("");
  const [busy, setBusy] = useState(false);

  function doCancel() {
    router.post(c.annuler_url, {}, {
      preserveScroll: true,
      onStart: () => setBusy(true),
      onFinish: () => {
        setBusy(false);
        setConfirmCancel(false);
      },
    });
  }

  function submitReview(e) {
    e.preventDefault();
    router.post(
      c.avis_url,
      { note: String(note), commentaire },
      {
        forceFormData: true,
        preserveScroll: true,
        onStart: () => setBusy(true),
        onFinish: () => {
          setBusy(false);
          setShowReview(false);
        },
      },
    );
  }

  return (
    <Card className="p-5 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-serif text-xl font-medium">Commande #{c.id}</span>
            <Badge tone={STATUS_TONE[c.statut] || "muted"} dot>{c.statut_label}</Badge>
            <Badge tone="muted">
              {c.mode_remise === "livraison" ? <Truck className="size-3" /> : <Store className="size-3" />}
              {c.mode_remise_label}
            </Badge>
          </div>
          <p className="mt-1 text-xs text-muted">
            Passée le {fmtDateTime(c.date)} · Vendeur :{" "}
            <Link href={c.vendeur_url} className="font-semibold text-ink hover:underline">{c.vendeur}</Link>
          </p>
          {c.mode_remise === "livraison" && c.adresse_livraison && (
            <p className="mt-1 flex items-center gap-1.5 text-xs text-muted">
              <MapPin className="size-3.5 text-green" /> Livraison : {c.adresse_livraison}
            </p>
          )}
          {c.statut === "annulee" && c.motif_annulation && (
            <p className="mt-1 text-xs text-[#b4532f]">Motif : {c.motif_annulation}</p>
          )}
        </div>
        <div className="text-right">
          <p className="text-xs text-muted">Total</p>
          <p className="font-serif text-2xl font-medium text-green">
            {Number(c.total).toLocaleString("fr-FR", { minimumFractionDigits: 2 })} DT
          </p>
        </div>
      </div>

      {/* Lignes */}
      <ul className="mt-4 flex flex-col gap-2">
        {c.lignes.map((l) => (
          <li key={l.id} className="flex items-center justify-between gap-3 rounded-2xl bg-pale/60 px-4 py-2.5 text-sm">
            <div className="flex min-w-0 items-center gap-2.5">
              <Package className="size-4 shrink-0 text-green" />
              {l.produit_url ? (
                <Link href={l.produit_url} className="truncate font-medium hover:underline">{l.titre}</Link>
              ) : (
                <span className="truncate font-medium text-muted">{l.titre}</span>
              )}
              <span className="shrink-0 text-xs text-muted">
                × {l.quantite} ({Number(l.prix_unitaire).toLocaleString("fr-FR", { minimumFractionDigits: 2 })} DT / {l.unite_label})
              </span>
            </div>
            <span className="shrink-0 font-semibold">{Number(l.sous_total).toLocaleString("fr-FR", { minimumFractionDigits: 2 })} DT</span>
          </li>
        ))}
      </ul>

      {/* Actions acheteur */}
      {c.statut === "en_attente" && (
        <div className="mt-4 flex flex-wrap items-center justify-end gap-2 pt-2">
          {!confirmCancel ? (
            <Btn variant="danger" size="sm" icon={XCircle} onClick={() => setConfirmCancel(true)}>
              Annuler la commande
            </Btn>
          ) : (
            <div className="flex items-center gap-2">
              <span className="text-xs text-muted">Confirmer l'annulation ?</span>
              <Btn variant="danger" size="sm" onClick={doCancel} disabled={busy}>Confirmer</Btn>
              <Btn variant="ghost" size="sm" onClick={() => setConfirmCancel(false)} disabled={busy}>Retour</Btn>
            </div>
          )}
        </div>
      )}

      {/* Avis sur le vendeur (commande remise uniquement) */}
      {c.avis && (
        <div className="mt-4 rounded-2xl border border-line bg-mint/40 px-4 py-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-green">Votre avis sur le vendeur</span>
            <span className="flex items-center gap-0.5 text-amber-500">
              {[1, 2, 3, 4, 5].map((i) => (
                <Star key={i} className={cn("size-3.5", i <= c.avis.note ? "fill-amber-400 text-amber-400" : "text-muted/40")} />
              ))}
            </span>
          </div>
          {c.avis.commentaire && <p className="mt-1 text-sm text-ink/80">{c.avis.commentaire}</p>}
        </div>
      )}

      {c.can_review && (
        <div className="mt-4 pt-2">
          {!showReview ? (
            <div className="flex justify-end">
              <Btn variant="lime" size="sm" icon={Star} onClick={() => setShowReview(true)}>
                Noter le vendeur
              </Btn>
            </div>
          ) : (
            <form onSubmit={submitReview} className="rounded-2xl border border-line bg-pale/60 p-4">
              <p className="text-sm font-semibold">Évaluer {c.vendeur}</p>
              <div className="mt-2 flex items-center gap-1.5">
                {[1, 2, 3, 4, 5].map((i) => (
                  <button
                    key={i}
                    type="button"
                    aria-label={`${i} étoile${i > 1 ? "s" : ""}`}
                    onClick={() => setNote(i)}
                    className="cursor-pointer p-1 transition hover:scale-110"
                  >
                    <Star className={cn("size-6", i <= note ? "fill-amber-400 text-amber-400" : "text-muted/40")} />
                  </button>
                ))}
                <span className="ml-2 text-xs font-semibold text-muted">{note} / 5</span>
              </div>
              <textarea
                rows={2}
                value={commentaire}
                onChange={(e) => setCommentaire(e.target.value)}
                placeholder="Commentaire optionnel sur la qualité et la remise…"
                className="mt-3 w-full rounded-2xl border border-line bg-paper px-3.5 py-2.5 text-sm outline-none focus:border-green"
              />
              <div className="mt-3 flex justify-end gap-2">
                <Btn variant="ghost" size="sm" onClick={() => setShowReview(false)} disabled={busy}>Annuler</Btn>
                <Btn type="submit" size="sm" disabled={busy}>Publier l'avis</Btn>
              </div>
            </form>
          )}
        </div>
      )}
    </Card>
  );
}

export default function Commandes({ commandes, statuts }) {
  const { urls } = usePage().props;
  const [status, setStatus] = useState("");
  const [sortOrder, setSortOrder] = useState("desc");

  const statusChips = [
    { value: "", label: "Toutes", count: commandes.length },
    ...statuts.map((s) => ({
      ...s,
      count: commandes.filter((c) => c.statut === s.value).length,
    })),
  ];

  const shown = useMemo(() => {
    const filtered = commandes.filter((c) => !status || c.statut === status);
    return [...filtered].sort((a, b) => {
      const da = new Date(a.date).getTime();
      const db = new Date(b.date).getTime();
      return sortOrder === "desc" ? db - da : da - db;
    });
  }, [commandes, status, sortOrder]);

  return (
    <>
      <Head title="Mes commandes" />
      <PageHeader
        eyebrow="Mon compte"
        title="Mes commandes"
        subtitle="Suivez l'avancement de vos achats sur le marché local."
        icon={ReceiptText}
      />

      {commandes.length === 0 ? (
        <EmptyState
          icon={ReceiptText}
          title="Aucune commande pour le moment"
          text="Ajoutez des produits locaux à votre panier pour passer votre première commande."
        >
          <Btn href={urls.marketplace}>Explorer le marché</Btn>
        </EmptyState>
      ) : (
        <>
          <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
            <Chips options={statusChips} value={status} onChange={setStatus} />
            <Btn
              variant="ghost"
              size="sm"
              icon={ArrowDownUp}
              onClick={() => setSortOrder((o) => (o === "desc" ? "asc" : "desc"))}
            >
              {sortOrder === "desc" ? "Plus récentes" : "Plus anciennes"}
            </Btn>
          </div>

          {shown.length === 0 ? (
            <EmptyState icon={ReceiptText} title="Aucune commande pour ce statut" text="Essayez un autre filtre.">
              <Btn variant="ghost" onClick={() => setStatus("")}>Tout afficher</Btn>
            </EmptyState>
          ) : (
            <div className="flex flex-col gap-4">
              {shown.map((c) => <CommandeCard key={c.id} c={c} />)}
            </div>
          )}
        </>
      )}
    </>
  );
}

Commandes.layout = appLayout;
