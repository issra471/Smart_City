// IA 1 : « Remplir depuis une photo ». La photo choisie est AUSSI la photo du signalement (même champ `photo`).
// L'IA ne bloque jamais le formulaire : toute erreur devient un message discret.
import { useCallback, useRef, useState } from "react";
import { usePage } from "@inertiajs/react";
import { Camera, CircleAlert, LoaderCircle, Sparkles } from "lucide-react";
import { Btn, cn } from "../lib/ui";
import { SuggereIA } from "./OrientationIA";

const MSG_INDISPONIBLE = "Suggestion automatique indisponible";

// Appelle POST /animaux/ia/predire-espece/ et garde l'état de l'analyse (chargement, erreur, résultat).
export function useAnalysePhoto(ia) {
  const { csrf_token } = usePage().props;
  const [etat, setEtat] = useState({ phase: "repos" }); // repos | chargement | ok | erreur
  const ctrl = useRef(null);

  const reset = useCallback(() => {
    ctrl.current?.abort();
    setEtat({ phase: "repos" });
  }, []);

  const analyser = useCallback(
    async (fichier) => {
      ctrl.current?.abort();
      if (!ia?.actif) return setEtat({ phase: "erreur", code: "ia_indisponible", message: MSG_INDISPONIBLE });
      if (!(fichier.type || "").startsWith("image/")) {
        return setEtat({ phase: "erreur", code: "fichier_non_image", message: "Ce fichier n'est pas une image : choisissez une photo JPEG, PNG ou WebP." });
      }
      if (!(ia.formats || []).includes(fichier.type)) {
        return setEtat({ phase: "erreur", code: "format_non_pris_en_charge", message: "Format non pris en charge pour l'analyse (JPEG, PNG ou WebP) : choisissez l'animal vous-même." });
      }
      if (fichier.size > ia.photo_max_mo * 1024 * 1024) {
        return setEtat({ phase: "erreur", code: "image_trop_grosse", message: `Photo trop lourde pour l'analyse (${ia.photo_max_mo} Mo maximum). Choisissez l'animal vous-même.` });
      }
      const c = new AbortController();
      ctrl.current = c;
      setEtat({ phase: "chargement" });
      try {
        const corps = new FormData();
        corps.append("image", fichier);
        const res = await fetch(ia.urls.predire_espece, {
          method: "POST",
          body: corps,
          credentials: "same-origin",
          headers: { "X-CSRFToken": csrf_token || "", Accept: "application/json" },
          signal: c.signal,
        });
        const data = await res.json().catch(() => null);
        if (!res.ok || !data?.ok) {
          return setEtat({ phase: "erreur", code: data?.code || "ia_indisponible", message: data?.message || MSG_INDISPONIBLE });
        }
        setEtat({ phase: "ok", resultat: data });
      } catch (e) {
        if (e.name !== "AbortError") setEtat({ phase: "erreur", code: "ia_indisponible", message: MSG_INDISPONIBLE });
      }
    },
    [ia, csrf_token],
  );

  return { etat, analyser, reset };
}

// Bouton bien visible du début du formulaire.
export function BoutonPhotoIA({ ia, onChoisir, chargement }) {
  const input = useRef(null);
  if (!ia) return null;
  if (!ia.actif) {
    return <p className="mb-5 flex items-center gap-2 text-xs text-muted"><CircleAlert className="size-3.5" /> {MSG_INDISPONIBLE}</p>;
  }
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-4 rounded-[1.5rem] border border-green/25 bg-mint/60 p-4 sm:p-5">
      <div className="flex items-center gap-3">
        <span className="grid size-12 place-items-center rounded-2xl bg-deep text-lime">
          <Camera className="size-6" />
        </span>
        <div>
          <p className="font-semibold">Gagnez du temps : partez d'une photo</p>
          <p className="text-sm text-muted">L'IA propose l'espèce, vous gardez toujours le dernier mot. La photo reste sur le serveur de la ville.</p>
        </div>
      </div>
      <input ref={input} type="file" accept={(ia.formats || []).join(",")} className="sr-only" data-testid="photo-ia-input" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) onChoisir(f); }} />
      <Btn size="lg" icon={chargement ? LoaderCircle : Sparkles} disabled={chargement} onClick={() => input.current.click()} className="bg-lime text-deep hover:bg-lime/80">
        Remplir depuis une photo
      </Btn>
    </div>
  );
}

const petitBouton = "cursor-pointer rounded-full border border-line bg-paper px-3 py-1 text-xs font-semibold transition hover:border-green hover:bg-mint";

// Résultat de l'analyse : aperçu, message selon la confiance et propositions du top 3.
export function ResultatPhotoIA({ etat, apercu, animals, animalActuel, onAppliquer }) {
  if (etat.phase === "repos") return null;
  const libelleAnimal = (v) => animals.find((a) => a.value === v)?.label || v;
  let corps = null;
  if (etat.phase === "chargement") {
    corps = (
      <p className="flex items-center gap-2 text-sm font-medium">
        <LoaderCircle className="size-4 animate-spin text-green" /> Analyse en cours…
      </p>
    );
  } else if (etat.phase === "erreur") {
    corps = (
      <p className="flex items-start gap-2 text-sm text-muted">
        <CircleAlert className="mt-0.5 size-4 shrink-0" /> {etat.message}
      </p>
    );
  } else {
    const { top3, niveau, confiance } = etat.resultat;
    const meilleur = top3[0];
    const pct = Math.round(confiance * 100);
    const autres = niveau === "faible" ? top3 : top3.slice(1);
    corps = (
      <div className="text-sm">
        {niveau === "eleve" && animalActuel === meilleur.animal && (
          <p className="flex flex-wrap items-center gap-2 font-medium">
            <SuggereIA>Suggéré par l'IA ({pct} %)</SuggereIA> {meilleur.libelle} détecté : champ « Quel animal ? » pré-rempli.
          </p>
        )}
        {niveau === "eleve" && animalActuel !== meilleur.animal && (
          <p className="flex flex-wrap items-center gap-2 font-medium">
            L'IA voit plutôt : {meilleur.libelle} ({pct} %).
            <button type="button" className={petitBouton} onClick={() => onAppliquer(meilleur, true)}>Appliquer {meilleur.libelle}</button>
          </p>
        )}
        {niveau === "moyen" && (
          <p className="flex flex-wrap items-center gap-2 font-medium">
            Peut-être un {meilleur.libelle.toLowerCase()} ? Vérifiez.
            {animalActuel !== meilleur.animal && (
              <button type="button" className={petitBouton} onClick={() => onAppliquer(meilleur, true)}>Appliquer : {meilleur.libelle}</button>
            )}
          </p>
        )}
        {niveau === "faible" && <p className="font-medium">Je ne suis pas sûr, choisissez manuellement.</p>}
        {autres.length > 0 && (
          <p className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted">
            {niveau === "faible" ? "Propositions peu fiables :" : "Autres propositions :"}
            {autres.map((t) => (
              <button key={t.classe} type="button" className={cn(petitBouton, "text-ink")} onClick={() => onAppliquer(t, false)} title={`Choisir : ${libelleAnimal(t.animal)}`}>
                {t.libelle} · {Math.round(t.probabilite * 100)} %
              </button>
            ))}
          </p>
        )}
      </div>
    );
  }
  return (
    <div className="mb-6 flex items-start gap-4 rounded-[1.5rem] border border-line bg-paper p-4" aria-live="polite">
      {apercu && <img src={apercu} alt="Photo analysée" className="size-20 shrink-0 rounded-2xl object-cover" />}
      <div className="min-w-0 flex-1">{corps}</div>
    </div>
  );
}
