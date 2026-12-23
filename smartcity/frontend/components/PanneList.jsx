// Pannes signalées par les citoyens en fin de trajet : l'admin marque le véhicule « réparé ».
// Les plus graves (gravité estimée par l'IA à partir de la photo) arrivent en premier.
import { useState } from "react";
import { Link, router, usePage } from "@inertiajs/react";
import { Bike, LoaderCircle, Sparkles, Wrench } from "lucide-react";
import { Btn, STATION_ICONS, cn, fmtRelative } from "../lib/ui";

const GRAVITE = { grave: "bg-coral text-paper", moyenne: "bg-[#f6c25b] text-deep", legere: "bg-ink/10 text-ink/70" };

function RepairButton({ p }) {
  const { url } = usePage();
  const [busy, setBusy] = useState(false);
  const repair = () => router.post(p.repair_url, { next: url }, { forceFormData: true, preserveScroll: true, onStart: () => setBusy(true), onFinish: () => setBusy(false) });
  return (
    <Btn size="sm" variant="soft" icon={busy ? undefined : Wrench} onClick={repair} disabled={busy}>
      {busy && <LoaderCircle className="size-3.5 animate-spin" />} Réparé
    </Btn>
  );
}

export default function PanneList({ pannes, showStation = false }) {
  return (
    <ul className="flex flex-col gap-2">
      {pannes.map((p) => {
        const Icon = STATION_ICONS[p.type] || Bike;
        return (
          <li key={p.id} className="flex flex-wrap items-center gap-3 rounded-2xl border border-coral/25 bg-coral/[0.06] p-3">
            {p.photo ? (
              <a href={p.photo} target="_blank" rel="noreferrer" title="Voir la photo" className="relative size-14 shrink-0 overflow-hidden rounded-xl ring-1 ring-coral/30">
                <img src={p.photo} alt={`Photo de la panne : ${p.type_label}`} loading="lazy" className="size-full object-cover transition hover:scale-105" />
              </a>
            ) : (
              <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-coral/15 text-[#b4532f]">
                <Icon className="size-5" />
              </span>
            )}
            <div className="min-w-0 flex-1">
              <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm font-semibold">
                {p.severity && <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-bold", GRAVITE[p.severity])}>{p.severity_label}</span>}
                {p.type_label}
                {showStation && (
                  <Link href={p.station_url} className="font-normal text-muted hover:underline">
                    à {p.station}
                  </Link>
                )}
                {p.problems.map((label) => (
                  <span key={label} className="rounded-full bg-paper px-2 py-0.5 text-[11px] font-semibold text-[#b4532f]">
                    {label}
                  </span>
                ))}
              </p>
              {p.comment && <p className="mt-1 text-[13px] text-ink/80 italic">« {p.comment} »</p>}
              {p.ai && p.ai !== p.comment && (
                <p className="mt-1 flex items-start gap-1 text-[12px] text-ink/65">
                  <Sparkles className="mt-0.5 size-3 shrink-0 text-green" /> IA : {p.ai}
                </p>
              )}
              <p className="mt-1 text-xs text-muted">
                Signalé par {p.user} · {fmtRelative(p.date)}
              </p>
            </div>
            <RepairButton p={p} />
          </li>
        );
      })}
    </ul>
  );
}
