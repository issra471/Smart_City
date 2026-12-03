// Mes notifications : tout l'historique de la cloche.
import { Head, Link, router } from "@inertiajs/react";
import { Bell, CheckCheck, MapPin, Settings2 } from "lucide-react";
import { NotifRow, useOpenNotification } from "../../components/NotificationBell";
import { appLayout } from "../../layouts/AppShell";
import { Btn, Card, EmptyState, PageHeader } from "../../lib/ui";

export default function NotificationsList({ notifications, unread, districts, actions }) {
  const open = useOpenNotification();
  const allRead = () => router.post(actions.all_read, {}, { preserveScroll: true });

  return (
    <>
      <Head title="Notifications" />
      <PageHeader eyebrow="Mon compte" title="Notifications" subtitle={unread ? `${unread} non lue${unread > 1 ? "s" : ""}` : "Tout est lu."} icon={Bell}>
        {unread > 0 && (
          <Btn variant="ghost" icon={CheckCheck} onClick={allRead}>
            Tout marquer comme lu
          </Btn>
        )}
        <Btn href={actions.preferences} icon={Settings2}>
          Mes quartiers et réglages
        </Btn>
      </PageHeader>

      <div className="mb-5 flex flex-wrap items-center gap-2 text-sm text-muted">
        <MapPin className="size-4 text-green" />
        {districts.length ? (
          <>
            Vous suivez :
            {districts.map((d) => (
              <span key={d} className="rounded-full bg-deep px-3 py-1 text-xs font-semibold text-lime">
                {d}
              </span>
            ))}
          </>
        ) : (
          <>
            Vous ne suivez aucun quartier.{" "}
            <Link href={actions.preferences} className="font-semibold text-green hover:underline">
              Choisir mon quartier
            </Link>
          </>
        )}
      </div>

      {notifications.length === 0 ? (
        <EmptyState icon={Bell} title="Aucune notification" text="Vous serez prévenu des nouveaux signalements dans vos quartiers et du suivi des vôtres." />
      ) : (
        <Card className="p-2">
          <ul className="flex flex-col gap-1">
            {notifications.map((n) => (
              <NotifRow key={n.id} n={n} onOpen={open} />
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}

NotificationsList.layout = appLayout;
