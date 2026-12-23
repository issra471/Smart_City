// Briques communes aux pages d'administration IA du transport (rééquilibrage, maintenance prédictive) :
// choix à bascule, chiffre clé, compteur +/−, et texte rédigé par l'IA à la demande (effet d'écriture).
import { useEffect, useState } from "react";
import { motion } from "motion/react";
import { AlertTriangle, Check, Copy, Info, LoaderCircle, Minus, Package, Plus, Sparkles } from "lucide-react";
import { cn } from "../lib/ui";

/** Choix à bascule : la pastille glisse d'une option à l'autre. */
export function Segmented({ id, label, hint, options, value, onChange, format }) {
  return (
    <div>
      <p className="mb-2 text-xs font-semibold tracking-[0.12em] text-muted uppercase">{label}</p>
      <div className="inline-flex rounded-full border border-line bg-pale p-1">
        {options.map((o) => (
          <button key={o} type="button" onClick={() => onChange(o)} aria-pressed={o === value} className={cn("relative cursor-pointer rounded-full px-4 py-1.5 text-sm font-semibold transition-colors", o === value ? "text-paper" : "text-muted hover:text-ink")}>
            {o === value && <motion.span layoutId={id} className="absolute inset-0 rounded-full bg-deep" transition={{ type: "spring", stiffness: 500, damping: 40 }} />}
            <span className="relative">{format(o)}</span>
          </button>
        ))}
      </div>
      {hint && <p className="mt-1.5 text-xs text-muted">{hint}</p>}
    </div>
  );
}

/** Chiffre clé. `dark` : la tuile principale ; `hot` : chiffre à surveiller (corail). */
export function Tile({ icon: Icon, value, label, sub, hot, dark }) {
  return (
    <div className={cn("relative overflow-hidden rounded-[1.6rem] p-5", dark ? "grain bg-deep text-paper" : "border border-line bg-paper")}>
      <span className={cn("relative grid size-10 place-items-center rounded-2xl", dark ? "bg-lime text-deep" : hot ? "bg-coral/15 text-[#b4532f]" : "bg-mint text-green")}>
        <Icon className="size-5" />
      </span>
      <p className={cn("relative mt-4 font-serif text-4xl leading-none tabular-nums", hot && "text-[#b4532f]")}>{value}</p>
      <p className={cn("relative mt-1.5 text-sm", dark ? "text-paper/70" : "text-muted")}>{label}</p>
      {sub && <p className={cn("relative mt-0.5 text-xs", dark ? "text-paper/45" : "text-muted/80")}>{sub}</p>}
    </div>
  );
}

export function Stepper({ value, min, max, onChange, less = "Un véhicule de moins", more = "Un véhicule de plus" }) {
  const btn = "grid size-8 cursor-pointer place-items-center rounded-full transition hover:bg-pale disabled:cursor-not-allowed disabled:opacity-30";
  return (
    <div className="inline-flex items-center rounded-full border border-line bg-paper">
      <button type="button" aria-label={less} disabled={value <= min} onClick={() => onChange(value - 1)} className={btn}>
        <Minus className="size-3.5" />
      </button>
      <span className="w-7 text-center text-sm font-bold tabular-nums">{value}</span>
      <button type="button" aria-label={more} disabled={value >= max} onClick={() => onChange(value + 1)} className={btn}>
        <Plus className="size-3.5" />
      </button>
    </div>
  );
}

const WARN = /^(Attention|À signaler)\s*:/i;
const BRING = /^(À emporter|À prévoir)\s*:/i;

/**
 * Texte de terrain rédigé par l'IA à la demande (feuille de route, ordre de travail) : titre, étapes numérotées,
 * alertes. Le serveur répond {texte, ia} ; ia = false quand le texte a été composé sans l'IA (secours).
 */
export function RedactionIA({ url, resetKey, empty, emptyLabel, icon: Icon, title, subtitle, cta = "Rédiger avec l'IA", loading = "L'IA rédige…", iaNote, fallbackNote, copiedLabel = "Copié" }) {
  const [state, setState] = useState({ status: "idle", text: "", ia: false });
  const [shown, setShown] = useState(0);
  const [copied, setCopied] = useState(false);

  useEffect(() => setState({ status: "idle", text: "", ia: false }), [resetKey]);

  useEffect(() => {
    if (!state.text) return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return setShown(state.text.length);
    setShown(0);
    const t = setInterval(() => setShown((n) => (n >= state.text.length ? (clearInterval(t), n) : n + 4)), 16);
    return () => clearInterval(t);
  }, [state.text]);

  const write = () => {
    setState({ status: "loading", text: "", ia: false });
    fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then((r) => r.json())
      .then((d) => setState({ status: d.erreur ? "error" : "done", text: d.texte || d.erreur || "", ia: !!d.ia }))
      .catch(() => setState({ status: "error", text: "L'IA n'est pas joignable pour le moment. Réessayez dans un instant.", ia: false }));
  };
  const copy = () => navigator.clipboard?.writeText(state.text).then(() => (setCopied(true), setTimeout(() => setCopied(false), 1800)));

  const lines = state.text.slice(0, shown).split("\n").filter((l, i, all) => l.trim() || i === all.length - 1);
  return (
    <section className="grain relative overflow-hidden rounded-[1.75rem] bg-deep p-6 text-paper">
      <div className="relative flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2.5 font-serif text-2xl">
            <Icon className="size-5 text-lime" /> {title}
          </h2>
          {subtitle && <p className="mt-0.5 text-sm text-paper/60">{subtitle}</p>}
        </div>
        {state.status === "done" && (
          <button type="button" onClick={copy} className="inline-flex cursor-pointer items-center gap-2 rounded-full border border-paper/20 px-3.5 py-2 text-[13px] font-semibold transition hover:bg-paper/10">
            {copied ? <Check className="size-4 text-lime" /> : <Copy className="size-4" />} {copied ? copiedLabel : "Copier"}
          </button>
        )}
      </div>

      <div className="relative mt-5">
        {state.status === "idle" && (
          <button
            type="button"
            onClick={write}
            disabled={empty}
            className="inline-flex cursor-pointer items-center gap-2 rounded-full bg-lime px-5 py-3 text-sm font-semibold text-deep transition hover:brightness-105 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Sparkles className="size-4" /> {empty ? emptyLabel : cta}
          </button>
        )}
        {state.status === "loading" && (
          <div className="space-y-2.5" aria-live="polite">
            <p className="flex items-center gap-2 text-sm text-paper/70">
              <LoaderCircle className="size-4 animate-spin" /> {loading}
            </p>
            {[78, 92, 64, 85].map((w, i) => (
              <div key={i} className="h-3 animate-pulse rounded-full bg-paper/10" style={{ width: `${w}%` }} />
            ))}
          </div>
        )}
        {(state.status === "done" || state.status === "error") && (
          <div className="space-y-2" aria-live="polite">
            {lines.map((l, i) => {
              const step = l.match(/^\s*(\d+)[.)]\s*(.*)$/);
              if (i === 0 && state.status === "done") return <p key={i} className="font-serif text-xl text-lime">{l}</p>;
              if (step)
                return (
                  <div key={i} className="flex gap-3 rounded-2xl bg-paper/[0.06] px-3.5 py-2.5 text-[15px]">
                    <span className="grid size-6 shrink-0 place-items-center rounded-full bg-lime text-xs font-bold text-deep">{step[1]}</span>
                    <span>{step[2]}</span>
                  </div>
                );
              if (WARN.test(l.trim()))
                return (
                  <p key={i} className="flex gap-2.5 rounded-2xl border border-[#f6b49b]/30 bg-[#e0603a]/15 px-3.5 py-2.5 text-[15px] text-[#ffd9c9]">
                    <AlertTriangle className="mt-0.5 size-4 shrink-0" /> <span>{l.trim()}</span>
                  </p>
                );
              if (BRING.test(l.trim()))
                return (
                  <p key={i} className="flex gap-2.5 rounded-2xl border border-lime/30 px-3.5 py-2.5 text-[15px]">
                    <Package className="mt-0.5 size-4 shrink-0 text-lime" /> <span>{l.trim()}</span>
                  </p>
                );
              return (
                <p key={i} className={cn("text-[15px] leading-relaxed", state.status === "error" ? "text-[#f6b49b]" : "text-paper/80")}>
                  {l}
                </p>
              );
            })}
            <p className="flex items-center gap-1.5 pt-2 text-xs text-paper/45">
              {state.ia ? <Sparkles className="size-3.5" /> : <Info className="size-3.5" />}
              {state.status === "error" ? (
                <button type="button" onClick={write} className="cursor-pointer underline">
                  Réessayer
                </button>
              ) : state.ia ? (
                iaNote
              ) : (
                fallbackNote
              )}
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
