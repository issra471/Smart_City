// Choisir ses quartiers (3 au plus) : sur la carte ou dans la liste.
import { Check, MapPin } from "lucide-react";
import QuartierMap from "./QuartierMap";
import { cn } from "../lib/ui";

export default function QuartierPicker({ quartiers, selected, onChange, max = 3, dark = false, mapClassName = "h-72" }) {
  const toggle = (id) => onChange(selected.includes(id) ? selected.filter((x) => x !== id) : selected.length < max ? [...selected, id] : selected);
  const full = selected.length >= max;

  return (
    <div className="flex flex-col gap-4">
      <div className="overflow-hidden rounded-[1.25rem] border border-line">
        <QuartierMap quartiers={quartiers} selected={selected} onToggle={toggle} className={mapClassName} />
      </div>
      <div className="flex flex-wrap gap-2">
        {quartiers.map((q) => {
          const on = selected.includes(q.id);
          return (
            <button
              key={q.id}
              type="button"
              aria-pressed={on}
              disabled={!on && full}
              onClick={() => toggle(q.id)}
              className={cn(
                "flex cursor-pointer items-center gap-2 rounded-full border px-4 py-2.5 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-40",
                on ? (dark ? "border-lime bg-lime text-deep" : "border-deep bg-deep text-lime") : dark ? "border-white/15 text-paper hover:bg-white/10" : "border-line bg-paper hover:border-ink/30",
              )}
            >
              {on ? <Check className="size-4" /> : <MapPin className="size-4 opacity-60" />}
              {q.name}
              {q.open > 0 && <span className={cn("rounded-full px-1.5 text-[11px]", on ? "bg-deep/15" : dark ? "bg-white/10" : "bg-ink/5 text-muted")}>{q.open} ouvert{q.open > 1 ? "s" : ""}</span>}
            </button>
          );
        })}
      </div>
      <p className={cn("text-xs", dark ? "text-paper/55" : "text-muted")}>
        {selected.length}/{max} quartiers suivis{full ? " · retirez-en un pour en choisir un autre" : " · maison, travail, famille…"}
      </p>
    </div>
  );
}
