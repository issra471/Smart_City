// IA 2 : section repliable « Symptômes observés » -> niveau d'urgence, prise en charge, pistes possibles.
// L'espèce utilisée est celle du formulaire (suggérée par l'IA 1 ou corrigée par le citoyen).
// Rien n'est modifié automatiquement dans le formulaire : le résultat est une information.
import { useEffect, useRef, useState } from "react";
import { usePage } from "@inertiajs/react";
import { ChevronDown, CircleAlert, LoaderCircle, Stethoscope } from "lucide-react";
import { Btn, cn } from "../lib/ui";
import { ResultatOrientation, AVERTISSEMENT_DEFAUT } from "./OrientationIA";

const INPUT = "mt-2 w-full rounded-2xl border border-line bg-paper px-4 py-3 text-[15px] font-normal text-ink outline-none transition focus:border-green focus:ring-4 focus:ring-green/10";
const MSG_INDISPONIBLE = "Suggestion automatique indisponible";

export const SYMPTOMES_VIDES = { symptomes: [], age: "adulte", duree: "0" };

export default function SymptomesIA({ ia, animal, onPickAnimal, value, onChange }) {
  const { csrf_token } = usePage().props;
  const config = ia?.config;
  const [ouvert, setOuvert] = useState(false);
  const [etat, setEtat] = useState({ phase: "repos" }); // repos | chargement | ok | erreur
  const ctrl = useRef(null);

  const espece = config?.especes.find((e) => e.animal === animal)?.value || "";
  const dureeNum = Number(value.duree);
  const dureeOk = value.duree !== "" && Number.isInteger(dureeNum) && dureeNum >= 0 && dureeNum <= (config?.duree_max_jours ?? 365);
  const pret = value.symptomes.length > 0 && !!espece && dureeOk;

  async function evaluer() {
    ctrl.current?.abort();
    const c = new AbortController();
    ctrl.current = c;
    setEtat({ phase: "chargement" });
    try {
      const res = await fetch(ia.urls.orienter, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf_token || "", Accept: "application/json" },
        body: JSON.stringify({ symptomes: value.symptomes, espece, age: value.age, duree_jours: dureeNum }),
        signal: c.signal,
      });
      const data = await res.json().catch(() => null);
      if (!res.ok || !data?.ok) return setEtat({ phase: "erreur", message: data?.message || MSG_INDISPONIBLE });
      setEtat({ phase: "ok", resultat: { ...data, pistes: data.pistes.map((p) => ({ label: p.libelle, probabilite: Math.round(p.probabilite * 100) })) } });
    } catch (e) {
      if (e.name !== "AbortError") setEtat({ phase: "erreur", message: MSG_INDISPONIBLE });
    }
  }

  // Évaluation automatique (léger debounce) dès que les symptômes, l'espèce, l'âge ou la durée changent.
  useEffect(() => {
    if (!pret) {
      ctrl.current?.abort();
      setEtat({ phase: "repos" });
      return;
    }
    const t = setTimeout(evaluer, 600);
    return () => clearTimeout(t);
  }, [value.symptomes, value.age, value.duree, espece]);

  if (!ia?.actif || !config) return null;

  const basculer = (s) => onChange({ ...value, symptomes: value.symptomes.includes(s) ? value.symptomes.filter((x) => x !== s) : [...value.symptomes, s] });
  const raison = !value.symptomes.length ? "Cochez au moins un symptôme." : !espece ? "Choisissez d'abord l'espèce." : !dureeOk ? `La durée doit être entre 0 et ${config.duree_max_jours} jours.` : "";

  return (
    <section className="mt-6 rounded-[1.5rem] border border-line bg-pale/50">
      <button type="button" aria-expanded={ouvert} onClick={() => setOuvert((o) => !o)} className="flex w-full cursor-pointer items-center justify-between gap-3 px-5 py-4 text-left">
        <span className="flex items-center gap-3">
          <span className="grid size-10 place-items-center rounded-xl bg-deep text-lime">
            <Stethoscope className="size-5" />
          </span>
          <span>
            <span className="block font-semibold">Symptômes observés <span className="text-xs font-normal text-muted">(facultatif)</span></span>
            <span className="block text-xs text-muted">{value.symptomes.length ? `${value.symptomes.length} coché${value.symptomes.length > 1 ? "s" : ""}` : "Aide à évaluer l'urgence"}</span>
          </span>
        </span>
        <ChevronDown className={cn("size-5 text-muted transition", ouvert && "rotate-180")} />
      </button>

      {ouvert && (
        <div className="border-t border-line px-5 pt-4 pb-5">
          {!espece && (
            <div className="mb-4 rounded-2xl border border-[#d99a16]/40 bg-[#f4c95d]/15 p-4">
              <p className="text-sm font-semibold">Quelle espèce ? <span className="font-normal text-muted">L'évaluation en a besoin.</span></p>
              <div className="mt-2 flex flex-wrap gap-2">
                {config.especes.map((e) => (
                  <button key={e.value} type="button" onClick={() => onPickAnimal(e.animal)} className="cursor-pointer rounded-full border border-line bg-paper px-3.5 py-1.5 text-sm font-semibold hover:border-green hover:bg-mint">
                    {e.label}
                  </button>
                ))}
              </div>
            </div>
          )}

          <fieldset>
            <legend className="sr-only">Symptômes</legend>
            <div className="grid gap-2 sm:grid-cols-2">
              {config.symptomes.map((s) => {
                const on = value.symptomes.includes(s.value);
                return (
                  <label key={s.value} className={cn("flex cursor-pointer items-center gap-3 rounded-2xl border px-3.5 py-2.5 text-sm transition", on ? "border-green bg-mint font-semibold" : "border-line bg-paper hover:border-green/40")}>
                    <input type="checkbox" checked={on} onChange={() => basculer(s.value)} className="size-4 accent-[#087a5b]" />
                    {s.label}
                  </label>
                );
              })}
            </div>
          </fieldset>

          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <label className="block text-sm font-semibold">
              Âge approximatif
              <select value={value.age} onChange={(e) => onChange({ ...value, age: e.target.value })} className={cn(INPUT, "cursor-pointer")}>
                {config.ages.map((a) => (
                  <option key={a.value} value={a.value}>{a.label}</option>
                ))}
              </select>
            </label>
            <label className="block text-sm font-semibold">
              Depuis combien de jours ?
              <input type="number" min={0} max={config.duree_max_jours} inputMode="numeric" value={value.duree} onChange={(e) => onChange({ ...value, duree: e.target.value })} className={INPUT} />
            </label>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Btn size="sm" icon={etat.phase === "chargement" ? LoaderCircle : Stethoscope} disabled={etat.phase === "chargement"} onClick={() => (pret ? evaluer() : setEtat({ phase: "erreur", message: raison }))}>
              Évaluer l'urgence
            </Btn>
            {etat.phase === "chargement" && <span className="flex items-center gap-2 text-sm text-muted"><LoaderCircle className="size-4 animate-spin" /> Analyse en cours…</span>}
            {!pret && etat.phase === "repos" && raison && <span className="text-xs text-muted">{raison}</span>}
          </div>

          <div className="mt-4" aria-live="polite">
            {etat.phase === "erreur" && (
              <p className="flex items-start gap-2 rounded-2xl bg-ink/5 px-4 py-3 text-sm text-muted">
                <CircleAlert className="mt-0.5 size-4 shrink-0" /> {etat.message}
              </p>
            )}
            {etat.phase === "ok" && <ResultatOrientation result={etat.resultat} />}
            {etat.phase !== "ok" && <p className="mt-3 text-xs text-muted">{config.avertissement || AVERTISSEMENT_DEFAUT}</p>}
          </div>
        </div>
      )}
    </section>
  );
}
