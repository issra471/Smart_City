// Bloc discret « Prix conseillé » affiché dans le formulaire de publication du Marché local.
// Jamais bloquant : informe le vendeur sans empêcher la soumission.
import { useEffect, useState } from "react";
import { usePage } from "@inertiajs/react";
import { AlertTriangle, Sparkles } from "lucide-react";
import { cn } from "../lib/ui";

function fmtQty(q, u) {
  if (!q || !u) return "";
  if (u === "kg") return q < 1 ? `${Math.round(q * 1000)} g` : `${q} kg`;
  if (u === "L") return q < 1 ? `${Math.round(q * 1000)} ml` : `${q} L`;
  return q === 1 ? "l'unité" : `${q} pièces`;
}

function fmtPrice(v) {
  const n = Number(v);
  if (!Number.isFinite(n)) return "";
  return n % 1 === 0 ? String(n) : n.toFixed(2).replace(".", ",");
}

export default function PriceAdvisorCard({ url, titre, description, categorie, quantite, unite, estBio, prix }) {
  const { csrf_token } = usePage().props;
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);

  // Appel serveur avec temporisation (500 ms) après saisie du titre, de la catégorie et de la quantité
  useEffect(() => {
    const cleanTitre = (titre || "").trim();
    if (!url || cleanTitre.length < 4 || !categorie) {
      setResult(null);
      return;
    }

    const controller = new AbortController();
    const timer = setTimeout(() => {
      setLoading(true);
      const body = {
        titre: cleanTitre,
        description: (description || "").trim(),
        categorie,
        quantite: String(quantite || "1"),
        unite: unite || "piece",
        bio: Boolean(estBio),
      };
      const cleanPrix = String(prix || "").trim().replace(",", ".");
      if (cleanPrix && Number(cleanPrix) > 0) {
        body.prix = cleanPrix;
      }

      fetch(url, {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrf_token || "",
          Accept: "application/json",
        },
        body: JSON.stringify(body),
        signal: controller.signal,
      })
        .then((r) => (r.ok ? r.json() : null))
        .then((data) => {
          if (data) setResult(data);
        })
        .catch(() => {
          // Ne jamais perturber la saisie du formulaire en cas d'erreur réseau
        })
        .finally(() => setLoading(false));
    }, 500);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [url, csrf_token, titre, description, categorie, quantite, unite, estBio, prix]);

  if (!result && !loading) return null;

  // Statuts sans donnée exploitable : discret ou rien du tout
  if (result && (result.statut === "pas_assez_de_donnees" || result.statut === "indisponible")) {
    return null;
  }

  // Évaluation instantanée côté affichage pendant la frappe du prix (le serveur reste la source de vérité à l'enregistrement)
  const prixNum = Number(String(prix || "").replace(",", "."));
  let alertType = result?.statut_alerte || "aucune";
  if (result && Number.isFinite(prixNum) && prixNum > 0 && result.prix_bas != null && result.prix_haut != null) {
    const mHaute = Number(result.marge_haute || 1.25);
    const mBasse = Number(result.marge_basse || 0.8);
    if (prixNum > Number(result.prix_haut) * mHaute) alertType = "eleve";
    else if (prixNum < Number(result.prix_bas) * mBasse) alertType = "bas";
    else alertType = "aucune";
  }

  const isSuspect = alertType === "eleve" || alertType === "bas";

  return (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        "rounded-2xl border px-4 py-3 text-sm transition",
        isSuspect
          ? "border-amber-300 bg-amber-50/80 text-amber-950"
          : "border-green/20 bg-mint/45 text-deep",
      )}
    >
      {loading && !result ? (
        <p className="text-xs text-muted">Estimation du prix du marché…</p>
      ) : result ? (
        <div className="flex flex-col gap-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="flex items-center gap-2 font-semibold">
              <Sparkles className="size-4 shrink-0 text-green" />
              <span>
                Prix conseillé :{" "}
                <span className="text-green">
                  {fmtPrice(result.prix_bas)} à {fmtPrice(result.prix_haut)} DT
                </span>
              </span>
            </p>
            <span className="text-[11px] font-medium text-muted">
              {fmtQty(result.quantite_estimee, result.unite_estimee)}
              {result.statut === "mode_degrade" ? " · mode simplifié" : ""}
            </span>
          </div>

          {isSuspect && (
            <p className="flex items-start gap-1.5 text-xs font-medium text-[#b4532f]">
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
              <span>
                {alertType === "eleve"
                  ? "Votre prix semble élevé par rapport au marché. Vous pouvez tout de même publier ; l'annonce sera simplement vérifiée par l'administration."
                  : "Votre prix semble anormalement bas par rapport au marché. Vous pouvez tout de même publier ; l'annonce sera simplement vérifiée par l'administration."}
              </span>
            </p>
          )}
        </div>
      ) : null}
    </div>
  );
}
