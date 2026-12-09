import { Head, usePage } from "@inertiajs/react";
import { AnimatePresence } from "motion/react";
import { CalendarHeart, Heart } from "lucide-react";
import { appLayout } from "../../layouts/AppShell";
import { Btn, EmptyState, PageHeader } from "../../lib/ui";
import { EventCard } from "./List";

export default function EvenementFavoris({ items }) {
  const { urls } = usePage().props;

  return (
    <>
      <Head title="Événements favoris" />
      <PageHeader
        eyebrow="Mon compte"
        title="Mes événements favoris"
        subtitle="Retrouvez les événements que vous avez enregistrés."
        icon={Heart}
      />

      {items.length === 0 ? (
        <EmptyState
          icon={Heart}
          title="Aucun événement favori"
          text="Cliquez sur le cœur d'un événement pour le retrouver facilement ici."
        >
          <Btn href={urls.evenements} icon={CalendarHeart}>Explorer les événements</Btn>
        </EmptyState>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          <AnimatePresence mode="popLayout">
            {items.map((e, i) => <EventCard key={e.id} e={e} index={i} />)}
          </AnimatePresence>
        </div>
      )}
    </>
  );
}

EvenementFavoris.layout = appLayout;
