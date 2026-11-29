// Pannes signalées par les citoyens en fin de trajet : l'admin marque le véhicule « réparé ».
import { useState } from "react";
import { Link, router, usePage } from "@inertiajs/react";
import { Bike, LoaderCircle, Wrench } from "lucide-react";
import { Btn, STATION_ICONS, fmtRelative } from "../lib/ui";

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
            <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-coral/15 text-[#b4532f]">
              <Icon className="size-5" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm font-semibold">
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
