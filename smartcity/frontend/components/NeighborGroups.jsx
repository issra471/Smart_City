// Groupes de citoyens proches (KNN) : nuage de points selon deux critères au choix.
import { useState } from "react";
import { Link, router } from "@inertiajs/react";
import { cn } from "../lib/ui";
import { scale } from "./ActivityLevels";
import { Tip } from "./Charts";

// Couleurs contrôlées pour le daltonisme ; chaque zone porte aussi le numéro de son groupe.
const COLORS = ["#087a5b", "#5b9be8", "#c4551a", "#7a2f8f", "#d8a51e"];

/** Contour convexe d'un ensemble de points [x, y]. */
function contour(points) {
  const p = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (p.length < 3) return p;
  const demi = (liste) => {
    const h = [];
    for (const c of liste) {
      while (h.length > 1 && (h.at(-1)[0] - h.at(-2)[0]) * (c[1] - h.at(-2)[1]) - (h.at(-1)[1] - h.at(-2)[1]) * (c[0] - h.at(-2)[0]) <= 0) h.pop();
      h.push(c);
    }
    return h.slice(0, -1);
  };
  return [...demi(p), ...demi(p.reverse())];
}

const Choix = ({ label, value, options, exclu, onChange }) => (
  <label className="min-w-0 flex-1 text-sm font-semibold sm:max-w-56">
    {label}
    <select value={value} onChange={(e) => onChange(e.target.value)} className="mt-1.5 w-full cursor-pointer rounded-xl border border-line bg-paper px-3 py-2.5 font-normal outline-none focus:border-green focus:ring-4 focus:ring-green/10">
      {options.map((o) => (
        <option key={o.value} value={o.value} disabled={o.value === exclu}>{o.label}</option>
      ))}
    </select>
  </label>
);

export default function NeighborGroups({ criteres, x, y, k, groupes, points }) {
  const [choisi, setChoisi] = useState(null); // index du point sélectionné
  const [survol, setSurvol] = useState(null);
  const [isole, setIsole] = useState(null); // groupe isolé
  const nom = (v) => criteres.find((c) => c.value === v).label;

  const changer = (axes) => {
    setChoisi(null);
    setSurvol(null);
    setIsole(null);
    const params = Object.fromEntries(new URLSearchParams(window.location.search));
    router.get(window.location.pathname, { ...params, x, y, ...axes }, { only: ["voisinage"], preserveScroll: true, preserveState: true, replace: true });
  };

  const ex = scale(points.map((p) => p.x));
  const ey = scale(points.map((p) => p.y));
  const actif = points[survol ?? choisi];
  const allumes = actif && new Set([survol ?? choisi, ...actif.voisins]);
  const selection = points[choisi];

  return (
    <div>
      <div className="mb-6 flex flex-wrap gap-3 print:hidden">
        <Choix label="Critère horizontal" value={x} options={criteres} exclu={y} onChange={(v) => changer({ x: v })} />
        <Choix label="Critère vertical" value={y} options={criteres} exclu={x} onChange={(v) => changer({ y: v })} />
      </div>

      {points.length === 0 ? (
        <p className="rounded-2xl bg-pale px-4 py-3 text-sm text-muted">Pas encore assez de comportements différents pour former des groupes avec ces critères.</p>
      ) : (
        <>
          <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {groupes.map((g, i) => (
              <button
                key={i}
                type="button"
                aria-pressed={isole === i}
                onClick={() => setIsole(isole === i ? null : i)}
                className={cn("cursor-pointer rounded-2xl border bg-paper p-4 text-left transition hover:border-green/50", isole === i ? "border-ink" : "border-line")}
              >
                <span className="flex items-center gap-2 text-sm font-semibold">
                  <i className="size-2.5 rounded-full" style={{ background: COLORS[i] }} /> Groupe {i + 1}
                  <span className="ml-auto font-normal text-muted">{g.citoyens} client{g.citoyens > 1 ? "s" : ""}</span>
                </span>
                {g.criteres.map((c) => (
                  <span key={c.label} className="mt-1.5 block text-sm">
                    {c.label} : <b className="font-semibold">{c.niveau}</b> <span className="text-xs text-muted">({c.moyenne.toLocaleString("fr-FR")} en moyenne)</span>
                  </span>
                ))}
              </button>
            ))}
          </div>

          <figure>
            <p className="mb-2 ml-8 text-xs text-muted">{nom(y)}</p>
            <div className="flex">
              <div className="relative h-96 w-8 shrink-0 text-[10px] text-muted tabular-nums">
                {ey.ticks.map((t) => (
                  <span key={t} className="absolute right-2 translate-y-1/2" style={{ bottom: `${ey.pos(t)}%` }}>{t}</span>
                ))}
              </div>
              <div className="relative h-96 min-w-0 flex-1 border-b border-l border-line" role="group" aria-label={`Nuage de points : ${nom(x)} et ${nom(y)} de chaque client, par groupe`}>
                {ey.ticks.map((t) => (
                  <i key={t} className="absolute inset-x-0 border-t border-line/50" style={{ bottom: `${ey.pos(t)}%` }} />
                ))}
                <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full overflow-visible">
                  {groupes.map((_, i) => {
                    const c = contour(points.filter((p) => p.groupe === i).map((p) => [ex.pos(p.x), 100 - ey.pos(p.y)]));
                    return <path key={i} d={`M${c.map((q) => q.join(" ")).join("L")}Z`} fill={COLORS[i]} stroke={COLORS[i]} strokeWidth="30" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" opacity={isole != null && isole !== i ? 0.04 : 0.14} />;
                  })}
                  {actif?.voisins.map((v) => (
                    <line key={v} x1={ex.pos(actif.x)} y1={100 - ey.pos(actif.y)} x2={ex.pos(points[v].x)} y2={100 - ey.pos(points[v].y)} className="stroke-ink" strokeOpacity="0.55" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
                  ))}
                </svg>
                {points.map((p, i) => {
                  const n = p.citoyens.length;
                  const taille = 11 + Math.min(17, Math.sqrt(n - 1) * 4);
                  const left = ex.pos(p.x);
                  const efface = (isole != null && isole !== p.groupe) || (allumes && !allumes.has(i));
                  return (
                    <button
                      key={`${p.x}-${p.y}`}
                      type="button"
                      aria-pressed={choisi === i}
                      aria-label={`${p.citoyens.map((c) => c.name).join(", ")} : ${nom(x)} ${p.x}, ${nom(y)} ${p.y}, groupe ${p.groupe + 1}`}
                      onMouseEnter={() => setSurvol(i)}
                      onMouseLeave={() => setSurvol(null)}
                      onClick={() => setChoisi(choisi === i ? null : i)}
                      className="group absolute grid size-7 -translate-x-1/2 translate-y-1/2 cursor-pointer place-items-center outline-none hover:z-20 focus-visible:z-20"
                      style={{ left: `${left}%`, bottom: `${ey.pos(p.y)}%` }}
                    >
                      <i className={cn("rounded-full ring-2 transition group-focus-visible:ring-ink", choisi === i ? "ring-ink" : "ring-paper", efface && "opacity-25")} style={{ width: taille, height: taille, background: COLORS[p.groupe] }} />
                      <Tip side={left < 30 ? "start" : left > 70 ? "end" : "center"} className="text-left">
                        <b>{p.citoyens.slice(0, 3).map((c) => c.name).join(", ")}{n > 3 && ` et ${n - 3} autres`}</b>
                        <br />
                        {nom(x)} : {p.x} · {nom(y)} : {p.y} · groupe {p.groupe + 1}
                      </Tip>
                    </button>
                  );
                })}
                {groupes.map((_, i) => {
                  // Étiquette au-dessus du point le plus haut du groupe.
                  const haut = points.filter((p) => p.groupe === i).reduce((a, b) => (b.y > a.y ? b : a));
                  return (
                    <span key={i} className={cn("pointer-events-none absolute -translate-x-1/2 rounded-full border border-line bg-paper px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap", isole != null && isole !== i && "opacity-30")} style={{ left: `clamp(34px, ${ex.pos(haut.x)}%, 100% - 34px)`, bottom: `calc(${ey.pos(haut.y)}% + 18px)` }}>
                      Groupe {i + 1}
                    </span>
                  );
                })}
              </div>
            </div>
            <div className="relative ml-8 h-5 text-[10px] text-muted tabular-nums">
              {ex.ticks.map((t) => (
                <span key={t} className="absolute top-1.5 -translate-x-1/2" style={{ left: `${ex.pos(t)}%` }}>{t}</span>
              ))}
            </div>
            <p className="mt-1 text-center text-xs text-muted">{nom(x)}</p>
            <figcaption className="mt-3 text-xs text-muted">Nombre sur 90 jours. Un gros point regroupe plusieurs clients identiques. Survolez un point pour voir ses {k} plus proches voisins, cliquez pour la liste des clients.</figcaption>
          </figure>

          {selection && (
            <div className="mt-4 rounded-2xl bg-pale px-4 py-3 text-sm" aria-live="polite">
              <p className="font-semibold">Groupe {selection.groupe + 1} · {nom(x)} : {selection.x} · {nom(y)} : {selection.y}</p>
              <p className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1">
                {selection.citoyens.map((c) => <Link key={c.id} href={c.url} className="font-semibold text-green hover:underline">{c.name}</Link>)}
              </p>
            </div>
          )}

          <details className="mt-5 print:hidden">
            <summary className="cursor-pointer text-sm font-semibold text-green">Voir la liste par groupe</summary>
            <ul className="mt-3 grid gap-4 md:grid-cols-2">
              {groupes.map((g, i) => (
                <li key={i} className="text-sm">
                  <p className="flex items-center gap-2 font-semibold"><i className="size-2.5 rounded-full" style={{ background: COLORS[i] }} /> Groupe {i + 1} ({g.citoyens})</p>
                  <p className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-xs">
                    {points.filter((p) => p.groupe === i).flatMap((p) => p.citoyens).map((c) => <Link key={c.id} href={c.url} className="font-semibold text-green hover:underline">{c.name}</Link>)}
                  </p>
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
    </div>
  );
}
