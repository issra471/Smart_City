import { useMemo, useState } from "react";
import { Head, Link, router, usePage } from "@inertiajs/react";
import { ArrowDownUp, CheckCircle2, MapPin, Package, PackageCheck, Store, Truck, XCircle } from "lucide-react";
import { appLayout } from "../../layouts/AppShell";
import { Badge, Btn, Card, Chips, EmptyState, PageHeader, STATUS_TONE, fmtDateTime } from "../../lib/ui";

function VenteCard({ v }) {
  const [confirmRefuse, setConfirmRefuse] = useState(false);
  const [motif, setMotif] = useState("");
  const [busy, setBusy] = useState(false);

  function postAction(url, payload = {}) {
    router.post(url, payload, {
      forceFormData: true,
      preserveScroll: true,
      onStart: () => setBusy(true),
      onFinish: () => {
        setBusy(false);
        setConfirmRefuse(false);
      },
    });
  }

  return (
    <Card className="p-5 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-serif text-xl font-medium">Vente #{v.id}</span>
            <Badge tone={STATUS_TONE[v.statut] || "muted"} dot>{v.statut_label}</Badge>
            <Badge tone="muted">
              {v.mode_remise === "livraison" ? <Truck className="size-3" /> : <Store className="size-3" />}
              {v.mode_remise_label}
            </Badge>
          </div>
          <p className="mt-1 text-xs text-muted">
            Reçue le {fmtDateTime(v.date)} · Acheteur : <strong className="text-ink">{v.acheteur}</strong>
          </p>
          {v.mode_remise === "livraison" && v.adresse_livraison && (
            <p className="mt-1 flex items-center gap-1.5 text-xs text-muted">
              <MapPin className="size-3.5 text-green" /> Adresse : {v.adresse_livraison}
            </p>
          )}
          {v.statut === "annulee" && v.motif_annulation && (
            <p className="mt-1 text-xs text-[#b4532f]">Motif : {v.motif_annulation}</p>
          )}
        </div>
        <div className="text-right">
          <p className="text-xs text-muted">Total</p>
          <p className="font-serif text-2xl font-medium text-green">
            {Number(v.total).toLocaleString("fr-FR", { minimumFractionDigits: 2 })} DT
          </p>
        </div>
      </div>

      {/* Lignes */}
      <ul className="mt-4 flex flex-col gap-2">
        {v.lignes.map((l) => (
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

      {/* Actions vendeur */}
      {(v.statut === "en_attente" || v.statut === "confirmee") && (
        <div className="mt-4 flex flex-wrap items-center justify-end gap-2 pt-2">
          {v.statut === "en_attente" && (
            <Btn size="sm" icon={CheckCircle2} onClick={() => postAction(v.confirmer_url)} disabled={busy}>
              Confirmer
            </Btn>
          )}
          {v.statut === "confirmee" && (
            <Btn variant="lime" size="sm" icon={PackageCheck} onClick={() => postAction(v.remettre_url)} disabled={busy}>
              Marquer comme remise
            </Btn>
          )}
          {!confirmRefuse ? (
            <Btn variant="danger" size="sm" icon={XCircle} onClick={() => setConfirmRefuse(true)} disabled={busy}>
              Refuser
            </Btn>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="text"
                value={motif}
                onChange={(e) => setMotif(e.target.value)}
                placeholder="Motif du refus (optionnel)"
                className="rounded-full border border-line bg-paper px-3 py-1.5 text-xs outline-none focus:border-green"
              />
              <Btn variant="danger" size="sm" onClick={() => postAction(v.refuser_url, { motif })} disabled={busy}>
                Confirmer le refus
              </Btn>
              <Btn variant="ghost" size="sm" onClick={() => setConfirmRefuse(false)} disabled={busy}>
                Annuler
              </Btn>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}

export default function Ventes({ ventes, statuts }) {
  const { urls } = usePage().props;
  const [status, setStatus] = useState("");
  const [sortOrder, setSortOrder] = useState("desc");

  const statusChips = [
    { value: "", label: "Toutes", count: ventes.length },
    ...statuts.map((s) => ({
      ...s,
      count: ventes.filter((v) => v.statut === s.value).length,
    })),
  ];

  const shown = useMemo(() => {
    const filtered = ventes.filter((v) => !status || v.statut === status);
    return [...filtered].sort((a, b) => {
      const da = new Date(a.date).getTime();
      const db = new Date(b.date).getTime();
      return sortOrder === "desc" ? db - da : da - db;
    });
  }, [ventes, status, sortOrder]);

  return (
    <>
      <Head title="Mes ventes" />
      <PageHeader
        eyebrow="Mon compte"
        title="Mes ventes"
        subtitle="Gérez les commandes reçues sur vos produits locaux."
        icon={Store}
      />

      {ventes.length === 0 ? (
        <EmptyState
          icon={Store}
          title="Aucune vente pour le moment"
          text="Publiez un produit sur le marché local pour recevoir des commandes."
        >
          <Btn href={urls.marketplace_create}>Publier un produit</Btn>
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
            <EmptyState icon={Store} title="Aucune vente pour ce statut" text="Essayez un autre filtre.">
              <Btn variant="ghost" onClick={() => setStatus("")}>Tout afficher</Btn>
            </EmptyState>
          ) : (
            <div className="flex flex-col gap-4">
              {shown.map((v) => <VenteCard key={v.id} v={v} />)}
            </div>
          )}
        </>
      )}
    </>
  );
}

Ventes.layout = appLayout;
