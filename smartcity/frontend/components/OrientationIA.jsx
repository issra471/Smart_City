// Orientation IA : badge d'urgence et carte de résultat, partagés par le formulaire de signalement,
// la page détail (admin et auteur) et la liste d'administration.
import { AlertTriangle, ClipboardList, Eye, Hospital, ShieldAlert, Sparkles, Stethoscope } from "lucide-react";
import { Badge, cn } from "../lib/ui";

export const AVERTISSEMENT_DEFAUT = "Aide à la décision. Ne remplace pas un vétérinaire.";

// Vert : surveiller · orange : consulter sous 48 h · rouge : urgence immédiate
export const URGENCE_STYLE = {
  surveiller: { icon: Eye, card: "border-green/30 bg-mint/60", chip: "bg-green text-paper", text: "text-green", badge: "green" },
  consulter_48h: { icon: Stethoscope, card: "border-[#e0922a]/50 bg-[#f4a340]/15", chip: "bg-[#e0922a] text-paper", text: "text-[#8a5206]", badge: "amber" },
  urgence_immediate: { icon: ShieldAlert, card: "border-[#d9442f]/50 bg-[#d9442f]/10", chip: "bg-[#d9442f] text-paper", text: "text-[#b3261e]", badge: "coral" },
};
const BADGE_CLASS = {
  surveiller: "bg-mint text-green",
  consulter_48h: "bg-[#f4a340]/25 text-[#8a5206]",
  urgence_immediate: "bg-[#d9442f]/15 text-[#b3261e]",
};

// Petit badge « IA : urgence immédiate » pour les listes et les en-têtes.
export function UrgenceIABadge({ urgence, className }) {
  if (!urgence) return null;
  return (
    <Badge tone="muted" className={cn(BADGE_CLASS[urgence.value], className)}>
      <Sparkles className="size-3" /> IA : {urgence.label.toLowerCase()}
    </Badge>
  );
}

export function SuggereIA({ className, children = "Suggéré par l'IA" }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full bg-lime/60 px-2.5 py-1 text-[11px] font-semibold tracking-wide whitespace-nowrap text-deep", className)}>
      <Sparkles className="size-3" /> {children}
    </span>
  );
}

// Carte de résultat. `result` : { urgence, urgence_label | urgence_libelle, prise_en_charge_label | ..._libelle,
// regle_securite, pistes: [{ label, probabilite }], avertissement }.
export function ResultatOrientation({ result, extra = null, compact = false }) {
  const u = URGENCE_STYLE[result.urgence] || URGENCE_STYLE.surveiller;
  const Icon = u.icon;
  const urgenceLabel = result.urgence_label || result.urgence_libelle;
  const priseLabel = result.prise_en_charge_label || result.prise_en_charge_libelle;
  const pistes = result.pistes || [];
  return (
    <div role="status" aria-live="polite" className={cn("rounded-[1.5rem] border-2 p-5", u.card)}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-3">
          <span className={cn("grid size-11 place-items-center rounded-2xl", u.chip)}>
            <Icon className="size-6" />
          </span>
          <div>
            <p className="text-[11px] font-semibold tracking-[0.14em] text-muted uppercase">Niveau d'urgence</p>
            <p className={cn("font-serif text-2xl leading-tight font-medium", u.text)}>{urgenceLabel}</p>
          </div>
        </div>
        <SuggereIA />
      </div>

      {result.regle_securite && (
        <p className="mt-4 flex items-start gap-2 rounded-2xl bg-[#d9442f] px-4 py-3 text-sm font-semibold text-paper">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" />
          Situation potentiellement grave : contactez un vétérinaire sans attendre.
        </p>
      )}

      {priseLabel && (
        <div className="mt-4 flex items-center gap-3 rounded-2xl bg-paper/80 px-4 py-3">
          <Hospital className={cn("size-5 shrink-0", u.text)} />
          <div>
            <p className="text-xs text-muted">Prise en charge conseillée</p>
            <p className="font-semibold">{priseLabel}</p>
          </div>
        </div>
      )}

      {pistes.length > 0 && !compact && (
        <div className="mt-4">
          <p className="flex items-center gap-1.5 text-xs font-semibold text-muted">
            <ClipboardList className="size-3.5" /> Pistes possibles <span className="font-normal">· pistes possibles, pas un diagnostic</span>
          </p>
          <ul className="mt-2 flex flex-wrap gap-2">
            {pistes.map((p) => (
              <li key={p.label} className="rounded-full bg-paper/80 px-3 py-1 text-sm">
                {p.label}
                {p.probabilite != null && <span className="ml-1.5 text-xs text-muted">{p.probabilite} %</span>}
              </li>
            ))}
          </ul>
        </div>
      )}

      {extra}

      <p className="mt-4 text-xs font-semibold text-ink/70">{result.avertissement || AVERTISSEMENT_DEFAUT}</p>
    </div>
  );
}
