// Mes salons de quartier (la Mairie voit tous les salons et les messages signalés).
import { isValidElement } from "react";
import { Head, Link } from "@inertiajs/react";
import { ChevronRight, MessagesSquare, ShieldAlert, Users } from "lucide-react";
import { adminLayout, appLayout } from "../../layouts/AppShell";
import { Btn, EmptyState, PageHeader, cn, fmtRelative } from "../../lib/ui";

export default function SalonList({ salons, staff, preferences_url }) {
  return (
    <>
      <Head title="Salons de quartier" />
      <PageHeader
        eyebrow={staff ? "Administration" : "Mon quartier"}
        title={staff ? "Salons de quartier" : "Mes salons"}
        subtitle={staff ? "Les discussions des habitants. Vous pouvez y répondre en tant que Mairie et retirer les messages signalés." : "Discutez avec vos voisins et partagez les problèmes de votre quartier."}
        icon={MessagesSquare}
      >
        {!staff && (
          <Btn href={preferences_url} variant="ghost">
            Changer mes quartiers
          </Btn>
        )}
      </PageHeader>

      {salons.length === 0 ? (
        <EmptyState icon={MessagesSquare} title="Aucun salon" text="Suivez un quartier pour rejoindre la discussion de ses habitants.">
          <Btn href={preferences_url}>Choisir mon quartier</Btn>
        </EmptyState>
      ) : (
        <ul className="grid gap-3 md:grid-cols-2">
          {salons.map((s) => (
            <li key={s.id}>
              <Link href={s.url} className={cn("group flex items-center gap-4 rounded-[1.5rem] border bg-paper p-4 transition hover:shadow-[0_18px_45px_#15362e17]", s.unread ? "border-green" : "border-line")}>
                <span className="relative grid size-14 shrink-0 place-items-center rounded-2xl bg-deep text-lime">
                  <MessagesSquare className="size-6" />
                  {s.unread > 0 && (
                    <span className="absolute -top-1.5 -right-1.5 grid min-w-6 place-items-center rounded-full border-2 border-paper bg-coral px-1 text-[11px] leading-5 font-bold text-paper tabular-nums">{s.unread}</span>
                  )}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="flex items-center gap-2 font-serif text-2xl leading-tight">
                    {s.name}
                    {s.flagged > 0 && (
                      <span className="flex items-center gap-1 rounded-full bg-coral/15 px-2 py-0.5 font-sans text-[11px] font-bold text-[#b4532f]">
                        <ShieldAlert className="size-3.5" /> {s.flagged} signalé{s.flagged > 1 ? "s" : ""}
                      </span>
                    )}
                  </p>
                  <p className={cn("mt-0.5 truncate text-sm", s.unread ? "font-semibold text-ink" : "text-muted")}>{s.last ? `${s.last.author} : ${s.last.text}` : "Pas encore de message"}</p>
                  <p className="mt-1 flex items-center gap-1 text-xs text-muted">
                    <Users className="size-3.5" /> {s.members} voisin{s.members > 1 ? "s" : ""}
                    {s.last && <> · {fmtRelative(s.last.date)}</>}
                  </p>
                </div>
                <ChevronRight className="size-5 text-muted transition group-hover:translate-x-0.5" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

SalonList.layout = (page) => {
  const props = isValidElement(page) ? page.props : page;
  return props?.staff ? adminLayout(page) : appLayout(page);
};
