import { useMemo, useState } from "react";
import { Head } from "@inertiajs/react";
import { History } from "lucide-react";
import { adminLayout } from "../../layouts/AppShell";
import { Badge, Btn, Chips, EmptyState, PageHeader, fmtDateTime } from "../../lib/ui";

const ACTION_TONE = {
  retrait_produit: "coral",
  retrait_signalement: "coral",
  rejet_signalement: "muted",
};

export default function MarketplaceHistorique({ entries, actions }) {
  const [action, setAction] = useState("");

  const actionChips = [
    { value: "", label: "Toutes", count: entries.length },
    ...actions.map((a) => ({
      ...a,
      count: entries.filter((e) => e.action === a.value).length,
    })),
  ];

  const shown = useMemo(
    () => entries.filter((e) => !action || e.action === action),
    [entries, action],
  );

  return (
    <>
      <Head title="Historique Marché local" />
      <PageHeader
        eyebrow="Administration · Marché local"
        title="Historique des actions"
        subtitle="Journal en lecture seule des interventions administratives sur le marché local."
        icon={History}
      />

      {entries.length === 0 ? (
        <EmptyState icon={History} title="Aucune action enregistrée" text="Les retraits et traitements de signalements apparaîtront ici." />
      ) : (
        <>
          <div className="mb-6">
            <Chips options={actionChips} value={action} onChange={setAction} />
          </div>

          {shown.length === 0 ? (
            <EmptyState icon={History} title="Aucune entrée" text="Essayez un autre filtre.">
              <Btn variant="ghost" onClick={() => setAction("")}>Tout afficher</Btn>
            </EmptyState>
          ) : (
            <div className="overflow-x-auto rounded-[1.75rem] border border-line bg-paper">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-line text-xs font-semibold text-muted uppercase">
                    <th className="px-4 py-3">Date</th>
                    <th className="px-4 py-3">Administrateur</th>
                    <th className="px-4 py-3">Action</th>
                    <th className="px-4 py-3">Cible</th>
                    <th className="px-4 py-3">Motif</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((e) => (
                    <tr key={e.id} className="border-b border-line last:border-0">
                      <td className="px-4 py-3 text-xs text-muted whitespace-nowrap">{fmtDateTime(e.date)}</td>
                      <td className="px-4 py-3 font-medium">{e.admin}</td>
                      <td className="px-4 py-3">
                        <Badge tone={ACTION_TONE[e.action] || "muted"}>{e.action_label}</Badge>
                      </td>
                      <td className="px-4 py-3 font-medium">{e.cible}</td>
                      <td className="px-4 py-3 text-muted">{e.motif}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </>
  );
}

MarketplaceHistorique.layout = adminLayout;
