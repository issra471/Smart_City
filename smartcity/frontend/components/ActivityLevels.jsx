// Niveaux d'activité trouvés par K-Means : compteurs, nuage de points et liste des citoyens.
import { useState } from "react";
import { Link } from "@inertiajs/react";
import { cn } from "../lib/ui";
import { Tip } from "./Charts";

// Couleurs validées pour le daltonisme ; la forme distingue aussi les niveaux (impression en noir et blanc).
const STYLES = [
  { color: "#d9742b", shape: "rotate-45 rounded-[2px]", text: "Presque aucune connexion ni action." },
  { color: "#3a7bb8", shape: "rounded-[2px]", text: "Se connectent de temps en temps." },
  { color: "#087a5b", shape: "rounded-full", text: "Se connectent et participent souvent." },
];
const TICKS = [0, 1, 3, 10, 30, 100, 300, 1000];

const Mark = ({ n, className }) => <i aria-hidden="true" className={cn("inline-block size-2.5 shrink-0", STYLES[n].shape, className)} style={{ background: STYLES[n].color }} />;

/** Échelle logarithmique (comme le modèle) : sans elle, les citoyens peu actifs seraient écrasés dans le coin. */
export function scale(values) {
  const top = TICKS.find((t) => t >= Math.max(3, ...values)) ?? Math.max(...values);
  return { ticks: TICKS.filter((t) => t <= top), pos: (v) => 4 + (Math.log1p(v) / Math.log1p(top)) * 92 };
}

function Scatter({ citoyens, niveaux, choix }) {
  const x = scale(citoyens.map((c) => c.connexions));
  const y = scale(citoyens.map((c) => c.actions));
  // Citoyens aux mêmes valeurs : un seul point, plus gros.
  const points = Object.values(
    citoyens.reduce((all, c) => {
      const key = `${c.connexions}-${c.actions}`;
      (all[key] ||= { key, ...c, noms: [] }).noms.push(c.name);
      return all;
    }, {}),
  );

  return (
    <figure>
      <p className="mb-2 text-xs text-muted">Actions (trajets, signalements, messages, marché)</p>
      <div className="flex">
        <div className="relative h-72 w-8 shrink-0 text-[10px] text-muted tabular-nums">
          {y.ticks.map((t) => (
            <span key={t} className="absolute right-2 translate-y-1/2" style={{ bottom: `${y.pos(t)}%` }}>{t}</span>
          ))}
        </div>
        <div className="relative h-72 min-w-0 flex-1 border-b border-l border-line" role="group" aria-label="Nuage de points : connexions et actions de chaque citoyen, par niveau d'activité">
          {y.ticks.map((t) => (
            <i key={t} className="absolute inset-x-0 border-t border-line/50" style={{ bottom: `${y.pos(t)}%` }} />
          ))}
          {points.map((p) => {
            const size = 11 + Math.min(13, Math.sqrt(p.noms.length - 1) * 4);
            const left = x.pos(p.connexions);
            return (
              <div
                key={p.key}
                tabIndex={0}
                aria-label={`${p.noms.join(", ")} : ${p.connexions} connexions, ${p.actions} actions, ${niveaux[p.niveau]}`}
                className={cn("group absolute grid size-7 -translate-x-1/2 translate-y-1/2 place-items-center outline-none hover:z-20 focus-visible:z-20", choix != null && choix !== p.niveau && "opacity-15")}
                style={{ left: `${left}%`, bottom: `${y.pos(p.actions)}%` }}
              >
                <i className={cn("ring-2 ring-paper transition-transform group-hover:scale-125 group-focus-visible:ring-ink", STYLES[p.niveau].shape)} style={{ width: size, height: size, background: STYLES[p.niveau].color }} />
                <Tip side={left < 30 ? "start" : left > 70 ? "end" : "center"}>
                  <b>{p.noms.slice(0, 3).join(", ")}{p.noms.length > 3 && ` et ${p.noms.length - 3} autres`}</b>
                  <br />
                  {p.connexions} connexions · {p.actions} actions · {niveaux[p.niveau]}
                </Tip>
              </div>
            );
          })}
        </div>
      </div>
      <div className="relative ml-8 h-5 text-[10px] text-muted tabular-nums">
        {x.ticks.map((t) => (
          <span key={t} className="absolute top-1.5 -translate-x-1/2" style={{ left: `${x.pos(t)}%` }}>{t}</span>
        ))}
      </div>
      <figcaption className="mt-1 text-center text-xs text-muted">Connexions sur 90 jours. Un gros point regroupe plusieurs citoyens identiques.</figcaption>
    </figure>
  );
}

export default function ActivityLevels({ niveaux, citoyens, simule }) {
  const [choix, setChoix] = useState(null);
  const total = citoyens.length;
  const liste = citoyens.filter((c) => choix == null || c.niveau === choix).sort((a, b) => b.niveau - a.niveau || b.actions - a.actions);

  return (
    <div>
      <div className="mb-7 grid gap-3 sm:grid-cols-3">
        {[2, 1, 0].map((n) => {
          const count = citoyens.filter((c) => c.niveau === n).length;
          return (
            <button
              key={n}
              type="button"
              aria-pressed={choix === n}
              onClick={() => setChoix(choix === n ? null : n)}
              className={cn("cursor-pointer rounded-2xl border bg-paper p-4 text-left transition hover:border-green/50", choix === n ? "border-ink" : "border-line")}
            >
              <span className="flex items-center gap-2 text-sm font-semibold"><Mark n={n} /> {niveaux[n]}</span>
              <span className="mt-2 flex items-baseline gap-2">
                <b className="font-serif text-4xl leading-none font-medium tabular-nums">{count}</b>
                <span className="text-sm text-muted">{total ? Math.round((count / total) * 100) : 0} %</span>
              </span>
              <span className="mt-2 block text-xs text-muted">{STYLES[n].text}</span>
            </button>
          );
        })}
      </div>

      {total > 0 && <Scatter citoyens={citoyens} niveaux={niveaux} choix={choix} />}

      {total > 0 && (
        <details className="mt-6 print:hidden">
          <summary className="cursor-pointer text-sm font-semibold text-green">
            Voir la liste ({liste.length}{choix != null && `, ${niveaux[choix].toLowerCase()}`})
          </summary>
          <div className="mt-3 max-h-80 overflow-auto">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-paper">
                <tr className="border-b border-line text-xs tracking-wide text-muted uppercase">
                  <th className="py-2 pr-4 font-semibold">Citoyen</th>
                  <th className="px-4 py-2 font-semibold">Niveau</th>
                  <th className="px-4 py-2 text-right font-semibold">Connexions</th>
                  <th className="py-2 pl-4 text-right font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody>
                {liste.map((c) => (
                  <tr key={c.id} className="border-b border-line/60 last:border-0">
                    <td className="py-2 pr-4"><Link href={c.url} className="font-semibold hover:underline">{c.name}</Link></td>
                    <td className="px-4 py-2 whitespace-nowrap"><Mark n={c.niveau} className="mr-2" />{niveaux[c.niveau]}</td>
                    <td className="px-4 py-2 text-right tabular-nums">{c.connexions}</td>
                    <td className="py-2 pl-4 text-right tabular-nums">{c.actions}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
      {simule && <p className="mt-6 rounded-2xl bg-pale px-4 py-3 text-xs text-muted">Modèle entraîné sur des données simulées.</p>}
    </div>
  );
}
