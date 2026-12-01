import { useState } from "react";
import { Head, Link, router, usePage } from "@inertiajs/react";
import { ArrowLeft, Ban, CalendarCheck, CalendarHeart, CheckCircle2, Clock, Globe, History, Mail, Monitor, PawPrint, Pencil, ShoppingBasket, TriangleAlert, UserPlus } from "lucide-react";
import BanUserModal from "../../components/BanUserModal";
import { adminLayout } from "../../layouts/AppShell";
import { Avatar, Badge, Btn, Card, EmptyState, fmtShort } from "../../lib/ui";

export default function UserDetail({ account, activity, connections = [] }) {
  const { auth, urls } = usePage().props;
  const [banOpen, setBanOpen] = useState(false);
  const isSelf = auth.user?.username === account.username;

  const rows = [
    [Mail, "E-mail", account.email || "Non renseigné"],
    [UserPlus, "Inscription", fmtShort(account.date_joined)],
    [Clock, "Dernière connexion", account.last_login ? fmtShort(account.last_login) : "Jamais"],
  ];
  const stats = [
    [activity.reservations, "Réservations", CalendarCheck],
    [activity.reports, "Signalements", TriangleAlert],
    [activity.observations, "Observations", PawPrint],
    [activity.events, "Événements", CalendarHeart],
    [activity.products, "Produits", ShoppingBasket],
  ];

  const unban = () => {
    router.post(
      account.ban_url,
      { action: "unban", next: window.location.pathname },
      { preserveScroll: true },
    );
  };

  return (
    <>
      <Head title={account.username} />
      <Link href={urls.admin_users} className="mb-5 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-muted hover:bg-mint hover:text-ink">
        <ArrowLeft className="size-4" /> Utilisateurs
      </Link>

      <section className="grain relative mb-6 overflow-hidden rounded-[2rem] bg-deep p-7 text-paper sm:p-10">
        <div aria-hidden="true" className="absolute -top-24 -right-16 size-80 animate-blob rounded-full bg-green/50 blur-3xl" />
        <div className="relative flex flex-wrap items-center gap-6">
          <Avatar initials={account.name.slice(0, 2).toUpperCase()} className="size-24 font-serif text-4xl" />
          <div className="min-w-0 flex-1">
            <p className="text-xs font-semibold tracking-[0.14em] text-lime uppercase">Utilisateur</p>
            <h1 className="mt-1 font-serif text-4xl leading-tight font-medium sm:text-5xl">{account.name}</h1>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <span className="text-sm text-paper/65">@{account.username}</span>
              {account.is_banned ? (
                <Badge tone="coral" className="bg-coral text-deep" dot>
                  {account.ban_permanent ? "Banni (permanent)" : `Suspendu jusqu'au ${fmtShort(account.banned_until)}`}
                </Badge>
              ) : (
                <Badge tone={account.is_active ? "lime" : "muted"} className={account.is_active ? "bg-lime text-deep" : "bg-white/15 text-paper"} dot>
                  {account.is_active ? "Actif" : "Désactivé"}
                </Badge>
              )}
              <Badge className="bg-white/15 text-paper">{account.is_superuser ? "Super-administrateur" : account.is_staff ? "Administrateur" : "Citoyen"}</Badge>
            </div>
            {account.is_banned && account.ban_reason && (
              <p className="mt-2 text-sm text-coral">Motif : {account.ban_reason}</p>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-3">
            {!isSelf && (
              account.is_banned ? (
                <Btn variant="soft" size="lg" icon={CheckCircle2} onClick={unban}>
                  Débannir
                </Btn>
              ) : (
                <Btn variant="danger" size="lg" icon={Ban} onClick={() => setBanOpen(true)}>
                  Bannir
                </Btn>
              )
            )}
            <Btn href={account.edit_url} variant="lime" size="lg" icon={Pencil}>
              Modifier
            </Btn>
          </div>
        </div>
      </section>

      <div className="grid items-start gap-6 lg:grid-cols-[1fr_1.4fr]">
        <Card className="p-7">
          <h2 className="font-serif text-2xl">Compte</h2>
          <dl className="mt-5 flex flex-col gap-4 text-sm">
            {rows.map(([Icon, label, value]) => (
              <div key={label} className="flex items-center justify-between gap-4">
                <dt className="flex items-center gap-2 text-muted">
                  <Icon className="size-4" /> {label}
                </dt>
                <dd className="text-right font-semibold break-all">{value}</dd>
              </div>
            ))}
          </dl>
        </Card>
        <Card className="p-7">
          <h2 className="font-serif text-2xl">Activité sur la plateforme</h2>
          <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-5">
            {stats.map(([n, label, Icon]) => (
              <div key={label} className="rounded-2xl bg-pale p-4">
                <Icon className="size-4 text-green" />
                <p className="mt-3 font-serif text-4xl leading-none font-medium">{n}</p>
                <p className="mt-1.5 text-xs text-muted">{label}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card className="mt-6 p-7">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-serif text-2xl">Historique des connexions</h2>
            <p className="mt-1 text-sm text-muted">Les 50 dernières connexions enregistrées pour ce compte.</p>
          </div>
          <Badge tone="green">{connections.length} connexion{connections.length > 1 ? "s" : ""}</Badge>
        </div>

        {connections.length === 0 ? (
          <div className="mt-5">
            <EmptyState icon={History} title="Aucune connexion enregistrée" text="L'historique apparaîtra dès que l'utilisateur se connectera." />
          </div>
        ) : (
          <div className="mt-5 overflow-x-auto">
            <table className="w-full min-w-[540px] text-left text-sm">
              <thead>
                <tr className="border-b border-line text-xs tracking-wide text-muted uppercase">
                  <th className="py-3 pr-4 font-semibold">Date &amp; heure</th>
                  <th className="px-4 py-3 font-semibold">Adresse IP</th>
                  <th className="py-3 pl-4 font-semibold">Appareil / Navigateur</th>
                </tr>
              </thead>
              <tbody>
                {connections.map((c) => (
                  <tr key={c.id} className="border-b border-line/60 last:border-0">
                    <td className="py-3 pr-4 font-medium whitespace-nowrap">
                      <span className="inline-flex items-center gap-2">
                        <Clock className="size-3.5 text-green" />
                        {fmtShort(c.logged_in_at)}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-muted whitespace-nowrap">
                      <span className="inline-flex items-center gap-1.5">
                        <Globe className="size-3.5" />
                        {c.ip_address}
                      </span>
                    </td>
                    <td className="py-3 pl-4 text-muted">
                      <span className="inline-flex items-center gap-1.5 break-all">
                        <Monitor className="size-3.5 shrink-0" />
                        <span className="line-clamp-1" title={c.user_agent}>{c.user_agent}</span>
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <BanUserModal user={banOpen ? account : null} onClose={() => setBanOpen(false)} />
    </>
  );
}

UserDetail.layout = adminLayout;
