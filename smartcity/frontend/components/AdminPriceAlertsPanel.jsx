// Panneau d'administration des annonces signalées automatiquement comme « prix suspect ».
import { useMemo, useState } from "react";
import { Link, router } from "@inertiajs/react";
import { AnimatePresence, motion } from "motion/react";
import { AlertTriangle, ArrowUpRight, CheckCircle2, ShieldAlert } from "lucide-react";
import { Badge, Chips, EmptyState, fmtRelative } from "../lib/ui";

function fmtPrice(v) {
  if (v == null || v === "") return "—";
  return `${Number(v).toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} DT`;
}

function AlertRow({ a }) {
  const [mode, setMode] = useState(null); // null | "ignorer" | "retirer"
  const [motif, setMotif] = useState("Prix suspect hors fourchette du marché");
  const [busy, setBusy] = useState(false);

  const isRetired = a.produit_statut === "retire";
  const isIgnored = a.decision_admin === "ignoree";

  function submitIgnore() {
    router.post(
      a.traiter_url,
      { decision: "ignorer" },
      {
        forceFormData: true,
        preserveScroll: true,
        onStart: () => setBusy(true),
        onFinish: () => {
          setBusy(false);
          setMode(null);
        },
      },
    );
  }

  function submitRetire(e) {
    e.preventDefault();
    if (motif.trim().length < 3) return;
    router.post(
      a.traiter_url,
      { decision: "retirer", motif: motif.trim() },
      {
        forceFormData: true,
        preserveScroll: true,
        onStart: () => setBusy(true),
        onFinish: () => {
          setBusy(false);
          setMode(null);
        },
      },
    );
  }

  return (
    <motion.tr layout initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="border-b border-line last:border-0">
      <td className="px-4 py-3">
        <div className="min-w-0">
          <Link href={a.produit_url} className="block truncate font-medium hover:underline">
            {a.produit_titre}
          </Link>
          <span className="text-xs text-muted">
            {a.vendeur} · {a.category_label}
          </span>
        </div>
      </td>
      <td className="px-4 py-3">
        <span className="font-semibold text-ink">{fmtPrice(a.prix_saisi)}</span>
      </td>
      <td className="hidden px-4 py-3 md:table-cell">
        <span className="font-medium text-green">{fmtPrice(a.prix_estime)}</span>
        <span className="block text-xs text-muted">
          [{fmtPrice(a.borne_basse)} – {fmtPrice(a.borne_haute)}]
        </span>
      </td>
      <td className="px-4 py-3">
        <Badge tone={a.statut_alerte === "eleve" ? "coral" : "amber"} dot>
          {a.statut_alerte === "eleve" ? "Élevé" : "Bas"}
          {a.ecart_pct != null ? ` (${a.ecart_pct > 0 ? "+" : ""}${a.ecart_pct}%)` : ""}
        </Badge>
      </td>
      <td className="hidden px-4 py-3 lg:table-cell">
        <span className="text-xs text-muted">{fmtRelative(a.date)}</span>
        {a.vue_par_admin && (
          <span className="block text-[11px] font-medium text-green">
            {a.decision_admin_label}
          </span>
        )}
      </td>
      <td className="px-4 py-3 text-right">
        <div className="flex flex-wrap items-center justify-end gap-2">
          <Link href={a.produit_url} className="rounded-full px-2.5 py-1 text-xs font-semibold text-green hover:bg-mint">
            Voir <ArrowUpRight className="mb-0.5 inline size-3" />
          </Link>
          {!isIgnored && !isRetired && (
            <button
              type="button"
              onClick={() => setMode((m) => (m === "ignorer" ? null : "ignorer"))}
              className="cursor-pointer rounded-full border border-line px-2.5 py-1 text-xs font-semibold text-ink hover:bg-pale"
            >
              {mode === "ignorer" ? "Annuler" : "Ignorer l'alerte"}
            </button>
          )}
          {!isRetired && (
            <button
              type="button"
              onClick={() => setMode((m) => (m === "retirer" ? null : "retirer"))}
              className="cursor-pointer rounded-full border border-coral/40 px-2.5 py-1 text-xs font-semibold text-[#b4532f] hover:bg-coral/10"
            >
              {mode === "retirer" ? "Annuler" : "Retirer"}
            </button>
          )}
        </div>

        <AnimatePresence>
          {mode === "ignorer" && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              className="mt-2 flex items-center justify-end gap-2 overflow-hidden"
            >
              <span className="text-xs text-muted">Marquer cette alerte comme vérifiée ?</span>
              <button
                type="button"
                disabled={busy}
                onClick={submitIgnore}
                className="cursor-pointer whitespace-nowrap rounded-full bg-mint px-3 py-1.5 text-xs font-semibold text-green hover:bg-mint/70 disabled:opacity-50"
              >
                Confirmer
              </button>
            </motion.div>
          )}
          {mode === "retirer" && (
            <motion.form
              onSubmit={submitRetire}
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              className="mt-2 flex items-center gap-2 overflow-hidden"
            >
              <input
                value={motif}
                onChange={(e) => setMotif(e.target.value)}
                placeholder="Motif (3 car. min)"
                className="w-full rounded-full border border-line bg-paper px-3 py-1.5 text-xs outline-none focus:border-green"
              />
              <button
                type="submit"
                disabled={busy || motif.trim().length < 3}
                className="cursor-pointer whitespace-nowrap rounded-full bg-coral/15 px-3 py-1.5 text-xs font-semibold text-[#b4532f] transition hover:bg-coral/25 disabled:opacity-50"
              >
                Confirmer
              </button>
            </motion.form>
          )}
        </AnimatePresence>
      </td>
    </motion.tr>
  );
}

export default function AdminPriceAlertsPanel({ alertes = [] }) {
  const [filterType, setFilterType] = useState(""); // "" | "non_vues" | "eleve" | "bas"

  const shown = useMemo(() => {
    return alertes.filter((a) => {
      if (filterType === "non_vues") return !a.vue_par_admin && a.produit_statut !== "retire";
      if (filterType === "eleve") return a.statut_alerte === "eleve";
      if (filterType === "bas") return a.statut_alerte === "bas";
      return true;
    });
  }, [alertes, filterType]);

  const filterChips = [
    { value: "", label: "Toutes", count: alertes.length },
    { value: "non_vues", label: "À vérifier", count: alertes.filter((a) => !a.vue_par_admin && a.produit_statut !== "retire").length },
    { value: "eleve", label: "Prix élevé", count: alertes.filter((a) => a.statut_alerte === "eleve").length },
    { value: "bas", label: "Prix bas", count: alertes.filter((a) => a.statut_alerte === "bas").length },
  ];

  if (alertes.length === 0) {
    return (
      <EmptyState
        icon={CheckCircle2}
        title="Aucun prix suspect détecté"
        text="Toutes les annonces évaluées se trouvent dans une fourchette raisonnable du marché."
      />
    );
  }

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <Chips options={filterChips} value={filterType} onChange={setFilterType} />
        <p className="flex items-center gap-1.5 text-xs text-muted">
          <ShieldAlert className="size-3.5 text-[#b4532f]" />
          Détection automatique non bloquante (modèle local)
        </p>
      </div>

      {shown.length === 0 ? (
        <EmptyState icon={AlertTriangle} title="Aucune alerte pour ce filtre" text="Essayez un autre filtre." />
      ) : (
        <div className="overflow-x-auto rounded-[1.75rem] border border-line bg-paper">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-line text-xs font-semibold text-muted uppercase">
                <th className="px-4 py-3">Produit / Vendeur</th>
                <th className="px-4 py-3">Prix saisi</th>
                <th className="hidden px-4 py-3 md:table-cell">Estimation & fourchette</th>
                <th className="px-4 py-3">Écart / Statut</th>
                <th className="hidden px-4 py-3 lg:table-cell">Date</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              <AnimatePresence>
                {shown.map((a) => (
                  <AlertRow key={a.id} a={a} />
                ))}
              </AnimatePresence>
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
