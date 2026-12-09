// Barre de progression en 4 étapes d'un signalement animal : Signalé → Pris en charge → En soins → Résolu.
import { Ban, Binoculars, Check, CircleCheck, Flag, HeartPulse, UserCheck } from "lucide-react";
import { Badge, cn, fmtShort, fmtTime } from "../lib/ui";

const STEP_ICONS = {
  signale: Flag,
  pris_en_charge: UserCheck,
  en_soins: HeartPulse,
  resolu: CircleCheck,
};

export default function ProgressStepper({ stepper, compact = false, className }) {
  if (!stepper) return null;

  // Cas particulier : simple observation (sans intervention)
  if (stepper.kind === "observation") {
    return (
      <div className={cn("flex items-center gap-2 rounded-2xl bg-[#3a7bb8]/10 px-3 py-2 text-xs text-[#2c5f8f]", className)}>
        <Binoculars className="size-3.5 shrink-0" />
        <span className="font-semibold">Observation partagée</span>
        {stepper.date && <span className="text-[#2c5f8f]/75">· {fmtShort(stepper.date)}</span>}
      </div>
    );
  }

  const steps = stepper.steps || [];
  const rejected = stepper.kind === "rejete";

  if (compact) {
    return (
      <div className={cn("mt-2.5 rounded-2xl bg-pale/80 px-3 py-2.5", className)}>
        <div className="grid grid-cols-4 gap-1.5">
          {steps.map((s, idx) => {
            const Icon = STEP_ICONS[s.key] || Flag;
            const isDone = s.status === "done";
            const isCurrent = s.status === "current";
            return (
              <div key={s.key} className="relative flex min-w-0 flex-col items-center text-center">
                {idx < steps.length - 1 && (
                  <span
                    aria-hidden="true"
                    className={cn(
                      "absolute top-3 left-1/2 h-0.5 w-full",
                      isDone ? "bg-green" : "bg-line",
                    )}
                  />
                )}
                <span
                  className={cn(
                    "relative z-10 grid size-6 place-items-center rounded-full border text-[10px] font-bold transition",
                    isDone && "border-green bg-green text-paper",
                    isCurrent && "border-deep/20 bg-lime text-deep ring-2 ring-lime/50",
                    s.status === "pending" && "border-line bg-paper text-muted",
                  )}
                >
                  {isDone ? <Check className="size-3" /> : <Icon className="size-3" />}
                </span>
                <span className={cn("mt-1 w-full text-[10px] leading-tight", isCurrent ? "font-bold text-ink" : isDone ? "font-semibold text-green" : "text-muted")}>
                  {s.label}
                </span>
                <span className="w-full truncate text-[9px] text-muted tabular-nums">
                  {s.duration || (s.date ? fmtTime(s.date) : "—")}
                </span>
              </div>
            );
          })}
        </div>
        {rejected && (
          <p className="mt-1.5 flex items-center gap-1 text-[10px] font-semibold text-[#b4532f]">
            <Ban className="size-3" /> Signalement rejeté{stepper.rejected_at ? ` le ${fmtShort(stepper.rejected_at)}` : ""}
          </p>
        )}
      </div>
    );
  }

  return (
    <div className={cn("flex flex-col gap-3", className)}>
      {(rejected || stepper.kind === "sans_partenaire") && (
        <div className="flex flex-wrap items-center gap-2">
          {rejected && (
            <Badge tone="coral">
              <Ban className="size-3" /> Rejeté{stepper.rejected_at ? ` · ${fmtShort(stepper.rejected_at)}` : ""}
            </Badge>
          )}
          {stepper.kind === "sans_partenaire" && (
            <Badge tone="amber">En attente d'affectation à un partenaire</Badge>
          )}
        </div>
      )}

      <ol className="grid grid-cols-1 gap-3 sm:grid-cols-4 sm:gap-2">
        {steps.map((s, idx) => {
          const Icon = STEP_ICONS[s.key] || Flag;
          const isDone = s.status === "done";
          const isCurrent = s.status === "current";
          return (
            <li key={s.key} className="relative flex items-start gap-3 sm:flex-col sm:items-center sm:text-center">
              {idx < steps.length - 1 && (
                <span
                  aria-hidden="true"
                  className={cn(
                    "hidden sm:block sm:absolute sm:top-5 sm:left-1/2 sm:h-0.5 sm:w-full",
                    isDone ? "bg-green" : "bg-line",
                  )}
                />
              )}
              <span
                className={cn(
                  "relative z-10 grid size-10 shrink-0 place-items-center rounded-full border-2 transition",
                  isDone && "border-green bg-green text-paper",
                  isCurrent && "border-deep/20 bg-lime text-deep ring-4 ring-lime/40",
                  s.status === "pending" && "border-line bg-paper text-muted",
                )}
              >
                {isDone ? <Check className="size-4" /> : <Icon className="size-4" />}
              </span>
              <div className="min-w-0 sm:mt-1.5">
                <p className={cn("text-sm leading-tight", isCurrent ? "font-bold text-ink" : isDone ? "font-semibold text-green" : "font-medium text-muted")}>
                  {s.label}
                </p>
                <p className="mt-0.5 text-[11px] text-muted tabular-nums">
                  {s.date ? fmtShort(s.date) : "En attente"}
                </p>
                {s.duration && (
                  <p className={cn("mt-0.5 inline-block rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums", isCurrent ? "bg-lime/50 text-deep" : "bg-mint text-green")}>
                    {isCurrent ? `Depuis ${s.duration}` : `Durée : ${s.duration}`}
                  </p>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
