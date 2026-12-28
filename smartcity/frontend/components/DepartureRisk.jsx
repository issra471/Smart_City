// Clients qui risquent de partir (réseau de neurones) : compteurs, nuage de points et clients à relancer.
import { useState } from "react";
import { Link } from "@inertiajs/react";
import { cn } from "../lib/ui";
import { scale } from "./ActivityLevels";
import { Tip } from "./Charts";

// Couleurs contrôlées pour le daltonisme ; la forme distingue aussi les niveaux.
const NIVEAUX = {
  faible: { label: "Fidèles", color: "#087a5b", shape: "rounded-full", text: "Risque de départ faible." },
  moyen: { label: "À surveiller", color: "#d8a51e", shape: "rounded-[2px]", text: "Leur activité devient fragile." },
  eleve: { label: "À relancer", color: "#c4551a", shape: "rotate-45 rounded-[2px]", text: "Ils risquent de ne plus revenir." },
};

const Mark = ({ n, className }) => <i aria-hidden="true" className={cn("inline-block size-2.5 shrink-0", NIVEAUX[n].shape, className)} style={{ background: NIVEAUX[n].color }} />;
const absence = (j) => (j === 0 ? "vu aujourd'hui" : `absent depuis ${j} jour${j > 1 ? "s" : ""}`);

function Nuage({ clients, choix }) {
  // Même échelle sur les deux axes : la diagonale veut dire « activité stable ».
  const s = scale(clients.flatMap((c) => [c.avant, c.maintenant]));
  const points = Object.values(
    clients.reduce((all, c) => {
      const key = `${c.avant}-${c.maintenant}-${c.niveau}`;
      (all[key] ||= { key, ...c, tous: [] }).tous.push(c);
      return all;
    }, {}),
  ).sort((a, b) => b.tous.length - a.tous.length); // les petits points au-dessus

  return (
    <figure>
      <p className="mb-2 ml-8 text-xs text-muted">Activité des 4 dernières semaines</p>
      <div className="flex">
        <div className="relative h-96 w-8 shrink-0 text-[10px] text-muted tabular-nums">
          {s.ticks.map((t) => (
            <span key={t} className="absolute right-2 translate-y-1/2" style={{ bottom: `${s.pos(t)}%` }}>{t}</span>
          ))}
        </div>
        <div className="relative h-96 min-w-0 flex-1 border-b border-l border-line" role="group" aria-label="Nuage de points : activité il y a un mois et activité récente de chaque client, par risque de départ">
          <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full">
            <path d="M0 100L100 100L100 0Z" fill="#c4551a" opacity="0.05" />
            <line x1="0" y1="100" x2="100" y2="0" className="stroke-muted" strokeOpacity="0.5" strokeDasharray="5 5" vectorEffect="non-scaling-stroke" />
          </svg>
          <span className="absolute top-3 left-3 text-[11px] text-muted">Activité en hausse</span>
          <span className="absolute right-3 bottom-10 text-[11px] text-muted">Activité en baisse</span>
          {points.map((p) => {
            const n = p.tous.length;
            const taille = 11 + Math.min(13, Math.sqrt(n - 1) * 4);
            const left = s.pos(p.avant);
            const risques = p.tous.map((c) => c.risque);
            const [min, max] = [Math.min(...risques), Math.max(...risques)];
            return (
              <div
                key={p.key}
                tabIndex={0}
                aria-label={`${p.tous.map((c) => c.name).join(", ")} : activité ${p.avant} puis ${p.maintenant}, risque ${max} %`}
                className={cn("group absolute grid size-7 -translate-x-1/2 translate-y-1/2 place-items-center outline-none hover:z-20 focus-visible:z-20", choix && choix !== p.niveau && "opacity-15")}
                style={{ left: `${left}%`, bottom: `${s.pos(p.maintenant)}%` }}
              >
                <i className={cn("ring-2 ring-paper transition-transform group-hover:scale-125 group-focus-visible:ring-ink", NIVEAUX[p.niveau].shape)} style={{ width: taille, height: taille, background: NIVEAUX[p.niveau].color }} />
                <Tip side={left < 30 ? "start" : left > 70 ? "end" : "center"}>
                  <b>{p.tous.slice(0, 3).map((c) => c.name).join(", ")}{n > 3 && ` et ${n - 3} autres`}</b>
                  <br />
                  Risque {min === max ? `${max} %` : `${min} à ${max} %`} · activité {p.avant} → {p.maintenant}
                </Tip>
              </div>
            );
          })}
        </div>
      </div>
      <div className="relative ml-8 h-5 text-[10px] text-muted tabular-nums">
        {s.ticks.map((t) => (
          <span key={t} className="absolute top-1.5 -translate-x-1/2" style={{ left: `${s.pos(t)}%` }}>{t}</span>
        ))}
      </div>
      <p className="mt-1 text-center text-xs text-muted">Activité des 4 semaines d'avant</p>
      <figcaption className="mt-3 text-xs text-muted">Activité = connexions + actions. Sur la ligne pointillée, elle est stable. Un gros point regroupe plusieurs clients.</figcaption>
    </figure>
  );
}

export default function DepartureRisk({ clients, partis, recents }) {
  const [choix, setChoix] = useState(null);
  const [tout, setTout] = useState(false);
  const liste = clients.filter((c) => (choix ? c.niveau === choix : c.niveau !== "faible"));

  if (clients.length === 0) return <p className="rounded-2xl bg-pale px-4 py-3 text-sm text-muted">Pas encore de client avec assez d'historique (4 semaines au minimum).</p>;

  return (
    <div>
      <div className="mb-7 grid gap-3 sm:grid-cols-3">
        {["eleve", "moyen", "faible"].map((n) => (
          <button
            key={n}
            type="button"
            aria-pressed={choix === n}
            onClick={() => setChoix(choix === n ? null : n)}
            className={cn("cursor-pointer rounded-2xl border bg-paper p-4 text-left transition hover:border-green/50", choix === n ? "border-ink" : "border-line")}
          >
            <span className="flex items-center gap-2 text-sm font-semibold"><Mark n={n} /> {NIVEAUX[n].label}</span>
            <b className="mt-2 block font-serif text-4xl leading-none font-medium tabular-nums">{clients.filter((c) => c.niveau === n).length}</b>
            <span className="mt-2 block text-xs text-muted">{NIVEAUX[n].text}</span>
          </button>
        ))}
      </div>

      <Nuage clients={clients} choix={choix} />

      <h3 className="mt-8 font-serif text-xl">{choix ? NIVEAUX[choix].label : "Clients à relancer ou à surveiller"} ({liste.length})</h3>
      {liste.length === 0 ? (
        <p className="mt-2 text-sm text-muted">Aucun client dans cette liste.</p>
      ) : (
        <ul className="mt-3 divide-y divide-line/60">
          {(tout ? liste : liste.slice(0, 6)).map((c) => (
            <li key={c.id} className="flex items-center gap-4 py-3 text-sm">
              <span className="flex w-16 items-center gap-2 font-semibold tabular-nums"><Mark n={c.niveau} /> {c.risque} %</span>
              <span className="min-w-0 flex-1">
                <Link href={c.url} className="font-semibold hover:underline">{c.name}</Link>
                <span className="block text-xs text-muted">Activité : {c.avant} → {c.maintenant} · {absence(c.absence)}</span>
                {c.niveau !== "faible" && <span className="mt-0.5 block text-xs text-green">{c.idee}</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
      {liste.length > 6 && <button type="button" onClick={() => setTout(!tout)} className="mt-2 cursor-pointer text-sm font-semibold text-green hover:underline print:hidden">{tout ? "Réduire la liste" : `Voir les ${liste.length}`}</button>}

      <p className="mt-6 rounded-2xl bg-pale px-4 py-3 text-xs text-muted">
        Risque = probabilité de n'avoir aucune activité pendant les 4 prochaines semaines, estimée par un réseau de neurones entraîné sur des clients simulés.
        {partis > 0 && ` ${partis} client${partis > 1 ? "s" : ""} sans activité depuis 12 semaines : déjà parti${partis > 1 ? "s" : ""}.`}
        {recents > 0 && ` ${recents} inscrit${recents > 1 ? "s" : ""} depuis moins de 4 semaines : trop tôt pour prédire.`}
      </p>
    </div>
  );
}
