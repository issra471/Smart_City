import { useMemo, useState } from "react";
import { Head, Link, router } from "@inertiajs/react";
import { ArrowUpRight, CheckCircle2, Flag, XCircle } from "lucide-react";
import { adminLayout } from "../../layouts/AppShell";
import { Badge, Btn, Card, Chips, EmptyState, PageHeader, fmtDateTime } from "../../lib/ui";

const SIGNALEMENT_TONE = {
  en_attente: "amber",
  traite: "green",
  rejete: "muted",
};

function SignalementRow({ s }) {
  const [action, setAction] = useState(null); // "retirer" | "rejeter" | null
  const [motif, setMotif] = useState("");
  const [busy, setBusy] = useState(false);

  function submit(e) {
    e.preventDefault();
    if (motif.trim().length < 3 || !action) return;
    router.post(
      s.traiter_url,
      { decision: action, motif: motif.trim() },
      {
        forceFormData: true,
        preserveScroll: true,
        onStart: () => setBusy(true),
        onFinish: () => {
          setBusy(false);
          setAction(null);
          setMotif("");
        },
      },
    );
  }

  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={SIGNALEMENT_TONE[s.statut] || "muted"} dot>{s.statut_label}</Badge>
            <Badge tone="coral">{s.motif_label}</Badge>
            <span className="text-xs text-muted">{fmtDateTime(s.date)}</span>
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <Link href={s.produit_url} className="font-serif text-xl font-medium hover:underline">
              {s.produit_titre}
            </Link>
            <ArrowUpRight className="size-3.5 text-muted" />
          </div>
          <p className="mt-1 text-xs text-muted">
            Vendeur : <strong className="text-ink">{s.vendeur}</strong> · Signalé par : <strong className="text-ink">{s.auteur}</strong>
          </p>
          {s.commentaire && (
            <p className="mt-2 rounded-2xl bg-pale/60 px-3.5 py-2.5 text-sm text-ink/85">{s.commentaire}</p>
          )}
          {s.statut !== "en_attente" && s.motif_decision && (
            <p className="mt-2 text-xs text-muted">
              Décision ({s.traite_par || "Admin"}) : <strong className="text-ink">{s.motif_decision}</strong>
            </p>
          )}
        </div>

        {s.statut === "en_attente" && (
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <Btn
              variant="danger"
              size="sm"
              icon={XCircle}
              onClick={() => setAction(action === "retirer" ? null : "retirer")}
            >
              Retirer le produit
            </Btn>
            <Btn
              variant="ghost"
              size="sm"
              icon={CheckCircle2}
              onClick={() => setAction(action === "rejeter" ? null : "rejeter")}
            >
              Rejeter le signalement
            </Btn>
          </div>
        )}
      </div>

      {action && (
        <form onSubmit={submit} className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
          <input
            type="text"
            value={motif}
            onChange={(e) => setMotif(e.target.value)}
            placeholder={
              action === "retirer"
                ? "Motif obligatoire du retrait du produit (3 car. min)…"
                : "Motif obligatoire du rejet du signalement (3 car. min)…"
            }
            className="min-w-[240px] flex-1 rounded-full border border-line bg-paper px-4 py-2 text-sm outline-none focus:border-green"
          />
          <Btn
            type="submit"
            variant={action === "retirer" ? "danger" : "primary"}
            size="sm"
            disabled={busy || motif.trim().length < 3}
          >
            {action === "retirer" ? "Confirmer le retrait" : "Confirmer le rejet"}
          </Btn>
          <Btn variant="ghost" size="sm" onClick={() => (setAction(null), setMotif(""))} disabled={busy}>
            Annuler
          </Btn>
        </form>
      )}
    </Card>
  );
}

export default function MarketplaceSignalements({ signalements, statuts, motifs }) {
  const [statut, setStatut] = useState("");
  const [motif, setMotif] = useState("");

  const statutChips = [
    { value: "", label: "Tous", count: signalements.length },
    ...statuts.map((st) => ({
      ...st,
      count: signalements.filter((s) => s.statut === st.value).length,
    })),
  ];
  const motifChips = [
    { value: "", label: "Tous motifs" },
    ...motifs,
  ];

  const shown = useMemo(
    () =>
      signalements.filter(
        (s) => (!statut || s.statut === statut) && (!motif || s.motif === motif),
      ),
    [signalements, statut, motif],
  );

  return (
    <>
      <Head title="Signalements Marché local" />
      <PageHeader
        eyebrow="Administration · Marché local"
        title="Signalements produits"
        subtitle="Traitez les signalements déposés par les citoyens sur les annonces du marché."
        icon={Flag}
      />

      {signalements.length === 0 ? (
        <EmptyState icon={Flag} title="Aucun signalement" text="Aucun produit du marché n'a été signalé pour le moment." />
      ) : (
        <>
          <div className="mb-3">
            <Chips options={statutChips} value={statut} onChange={setStatut} />
          </div>
          <div className="mb-6">
            <Chips options={motifChips} value={motif} onChange={setMotif} />
          </div>

          {shown.length === 0 ? (
            <EmptyState icon={Flag} title="Aucun signalement" text="Aucun résultat pour ces filtres.">
              <Btn variant="ghost" onClick={() => (setStatut(""), setMotif(""))}>Tout afficher</Btn>
            </EmptyState>
          ) : (
            <div className="flex flex-col gap-4">
              {shown.map((s) => <SignalementRow key={s.id} s={s} />)}
            </div>
          )}
        </>
      )}
    </>
  );
}

MarketplaceSignalements.layout = adminLayout;
