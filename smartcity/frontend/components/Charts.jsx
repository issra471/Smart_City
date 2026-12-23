// Petits graphiques sans librairie : barres verticales, barre horizontale, carte de chaleur.
// Une seule teinte (le vert de l'app) ; chaque mesure a son infobulle au survol.
import { cn } from "../lib/ui";

/** Côté d'ancrage de l'infobulle selon la place de la barre : au bord, elle s'ouvre vers l'intérieur (pas de débordement sur mobile). */
export const tipSide = (i, n) => (i < n / 4 ? "start" : i >= n - n / 4 ? "end" : "center");
const TIP_SIDE = { center: "left-1/2 -translate-x-1/2", start: "left-0", end: "right-0" };

/** Infobulle affichée au survol de son parent `group`. */
export function Tip({ children, className, side = "center" }) {
  return (
    <span className={cn("pointer-events-none absolute bottom-full z-10 mb-1.5 rounded-lg", TIP_SIDE[side], "bg-deep px-2.5 py-1.5 text-[11px] leading-tight whitespace-nowrap text-paper opacity-0 shadow-lg transition group-hover:opacity-100 group-focus-visible:opacity-100", className)}>
      {children}
    </span>
  );
}

/** Barres verticales. `highlight` : index mis en avant (pointe, mois choisi). */
export function Bars({ values, labels, tips, highlight = null, showLabel = () => true, height = "h-40", ariaLabel }) {
  const max = Math.max(1, ...values);
  return (
    <div role="img" aria-label={ariaLabel}>
      <div className={cn("flex items-end gap-[2px] border-b border-line", height)}>
        {values.map((v, i) => (
          <div key={i} tabIndex={0} className="group relative flex h-full flex-1 cursor-default items-end outline-none">
            <div
              className={cn("w-full rounded-t-[4px] transition-colors", i === highlight ? "bg-deep" : "bg-green/60 group-hover:bg-green")}
              style={{ height: v ? `max(3px, ${(v / max) * 100}%)` : 0 }}
            />
            <Tip side={tipSide(i, values.length)}>{tips ? tips[i] : v}</Tip>
          </div>
        ))}
      </div>
      <div className="mt-1.5 flex gap-[2px]">
        {labels.map((l, i) => (
          <span key={i} className={cn("flex-1 text-center text-[10px] tabular-nums", i === highlight ? "font-bold text-ink" : "text-muted")}>
            {showLabel(i) ? l : ""}
          </span>
        ))}
      </div>
    </div>
  );
}

/** Barres groupées : deux mesures de même unité côte à côte (ex. reçus / réparés). Couleurs validées pour le daltonisme. */
export function GroupedBars({ data, series, height = "h-48", ariaLabel, gap = "gap-3", showLabel = () => true }) {
  const max = Math.max(1, ...data.flatMap((d) => series.map((s) => d[s.key])));
  return (
    <div role="img" aria-label={ariaLabel}>
      <div className="mb-3 flex flex-wrap gap-4 text-xs text-muted">
        {series.map((s) => (
          <span key={s.key} className="flex items-center gap-1.5">
            <i className="size-2.5 rounded-[3px]" style={{ background: s.color }} /> {s.label}
          </span>
        ))}
      </div>
      <div className={cn("flex items-end border-b border-line", gap, height)}>
        {data.map((d, i) => (
          <div key={d.label} tabIndex={0} className="group relative flex h-full min-w-0 flex-1 items-end justify-center gap-[2px] outline-none">
            {series.map((s) => (
              <div key={s.key} className="w-full max-w-7 rounded-t-[4px] transition-opacity group-hover:opacity-85" style={{ background: s.color, height: d[s.key] ? `max(3px, ${(d[s.key] / max) * 100}%)` : 0 }} />
            ))}
            <Tip side={tipSide(i, data.length)}>
              <b>{d.label}</b> · {series.map((s) => `${s.label.toLowerCase()} : ${d[s.key]}`).join(" · ")}
            </Tip>
          </div>
        ))}
      </div>
      <div className={cn("mt-1.5 flex", gap)}>
        {data.map((d, i) => (
          <span key={d.label} className="min-w-0 flex-1 text-center text-[10px] whitespace-nowrap text-muted">
            {showLabel(i) ? d.label : ""}
          </span>
        ))}
      </div>
    </div>
  );
}

/** Une ligne de classement : libellé, barre proportionnelle, valeur. */
export function HBar({ label, value, display = value, max, sub, icon: Icon, strong = false }) {
  return (
    <li>
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <span className="flex min-w-0 items-center gap-2 truncate font-medium">
          {Icon && <Icon className="size-4 shrink-0 text-green" />}
          {label}
        </span>
        <span className="shrink-0 font-semibold tabular-nums">{display}</span>
      </div>
      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-ink/5">
        <div className={cn("h-full rounded-full", strong ? "bg-deep" : "bg-green/70")} style={{ width: `${max ? Math.max(2, (value / max) * 100) : 0}%` }} />
      </div>
      {sub && <p className="mt-1 text-xs text-muted">{sub}</p>}
    </li>
  );
}

/** Carte de chaleur jours × heures : plus la case est foncée, plus il y a de départs. */
export function Heatmap({ data, days }) {
  const max = Math.max(1, ...data.flat());
  return (
    <div className="overflow-x-auto">
      <div className="min-w-[38rem]" role="img" aria-label="Départs par jour de la semaine et par heure">
        <div className="ml-12 grid grid-cols-24 gap-[2px] pb-1">
          {Array.from({ length: 24 }, (_, h) => (
            <span key={h} className="text-center text-[10px] text-muted tabular-nums">
              {h % 3 === 0 ? `${h}h` : ""}
            </span>
          ))}
        </div>
        {data.map((row, d) => (
          <div key={d} className="flex items-center gap-2 pb-[2px]">
            <span className="w-10 shrink-0 text-right text-[11px] font-medium text-muted">{days[d].slice(0, 3)}.</span>
            <div className="grid flex-1 grid-cols-24 gap-[2px]">
              {row.map((v, h) => (
                <div
                  key={h}
                  tabIndex={0}
                  className={cn("group relative aspect-square rounded-[4px] outline-none", !v && "bg-ink/5")}
                  style={v ? { backgroundColor: `rgb(8 122 91 / ${0.12 + 0.88 * (v / max)})` } : undefined}
                >
                  <Tip side={tipSide(h, 24)}>
                    {days[d]} {h}h–{h + 1}h : <b>{v}</b> départ{v > 1 ? "s" : ""}
                  </Tip>
                </div>
              ))}
            </div>
          </div>
        ))}
        <div className="mt-3 ml-12 flex items-center gap-2 text-[11px] text-muted">
          moins
          <span className="h-2.5 w-28 rounded-full" style={{ background: "linear-gradient(90deg, rgb(8 122 91 / .12), rgb(8 122 91 / 1))" }} />
          plus de départs
        </div>
      </div>
    </div>
  );
}
