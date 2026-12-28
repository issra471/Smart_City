import { Head, Link, router, usePage } from "@inertiajs/react";
import { ArrowLeft, Ban, ChartColumn, CheckCircle2, LogIn, Printer, ScanFace, UserPlus, Users } from "lucide-react";
import ActivityLevels from "../../components/ActivityLevels";
import DepartureRisk from "../../components/DepartureRisk";
import NeighborGroups from "../../components/NeighborGroups";
import { GroupedBars, HBar, Heatmap } from "../../components/Charts";
import { adminLayout } from "../../layouts/AppShell";
import { Avatar, Btn, Card, Chips, PageHeader, cn, fmtShort } from "../../lib/ui";

const SIGNUP_COLOR = "#3a7bb8";
const LOGIN_COLOR = "#087a5b";

function Tile({ icon: Icon, value, label, tone, dark }) {
  return (
    <div className={cn("rounded-[1.5rem] p-5", dark ? "grain relative overflow-hidden bg-deep text-paper" : "border border-line bg-paper")}>
      <span className={cn("grid size-10 place-items-center rounded-2xl", dark ? "bg-lime text-deep" : tone === "hot" ? "bg-coral/15 text-[#b4532f]" : "bg-mint text-green")}>
        <Icon className="size-5" />
      </span>
      <p className={cn("mt-4 font-serif text-4xl leading-none tabular-nums", tone === "hot" && "text-[#b4532f]")}>{value}</p>
      <p className={cn("mt-1.5 text-sm", dark ? "text-paper/60" : "text-muted")}>{label}</p>
    </div>
  );
}

function Section({ title, hint, children, className }) {
  return (
    <Card className={cn("p-6", className)}>
      <h2 className="font-serif text-2xl">{title}</h2>
      {hint && <p className="mt-0.5 mb-5 text-sm text-muted">{hint}</p>}
      {children}
    </Card>
  );
}

export default function UsersStats({ period, periods, kpis, breakdown, timeline, heatmap, days, cities, top_users, niveaux, departs, voisinage, segments }) {
  const { urls } = usePage().props;
  const setPeriod = (p) => router.get(window.location.pathname, { ...Object.fromEntries(new URLSearchParams(window.location.search)), periode: p }, { preserveScroll: true, preserveState: true, replace: true });

  const maxStatus = Math.max(1, ...breakdown.status.map((s) => s.count));
  const maxRole = Math.max(1, ...breakdown.roles.map((r) => r.count));
  const maxSec = Math.max(1, ...breakdown.security.map((s) => s.count));
  const maxCity = Math.max(1, ...cities.map((c) => c.count));

  return (
    <>
      <Head title="Statistiques des utilisateurs" />
      <Link href={urls.admin_users} className="mb-5 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-muted hover:bg-mint hover:text-ink print:hidden">
        <ArrowLeft className="size-4" /> Utilisateurs
      </Link>

      <PageHeader eyebrow="Gestion" title="Statistiques utilisateurs" subtitle="Inscriptions, connexions, sécurité Face ID et répartition des comptes." icon={ChartColumn}>
        <Btn variant="soft" icon={Printer} onClick={() => window.print()} className="print:hidden">
          Exporter PDF
        </Btn>
      </PageHeader>

      <div className="mb-6 print:hidden">
        <Chips options={periods} value={period} onChange={setPeriod} />
      </div>

      <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <Tile icon={Users} value={kpis.total} label="comptes au total" dark />
        <Tile icon={UserPlus} value={kpis.new_users} label="nouvelles inscriptions" />
        <Tile icon={CheckCircle2} value={kpis.active} label="comptes actifs" />
        <Tile icon={Ban} value={kpis.banned} label="bannis / suspendus" tone={kpis.banned ? "hot" : null} />
        <Tile icon={ScanFace} value={kpis.face_id} label="Face ID activé" />
        <Tile icon={LogIn} value={kpis.connections} label="connexions" />
      </div>

      <div className="flex flex-col gap-5">
        {niveaux && (
          <Section title="Niveau d'activité des citoyens" hint={`Classement par notre modèle K-Means, d'après les 90 derniers jours (${niveaux.citoyens.length} citoyen${niveaux.citoyens.length > 1 ? "s" : ""}). Cliquez sur un niveau pour l'isoler.`}>
            <ActivityLevels {...niveaux} />
          </Section>
        )}

        {departs && (
          <Section title="Clients qui risquent de partir" hint="Notre réseau de neurones lit l'activité des 12 dernières semaines et prédit qui ne reviendra pas le mois prochain.">
            <DepartureRisk {...departs} />
          </Section>
        )}

        {voisinage && (
          <Section title="Groupes de citoyens proches" hint="Choisissez deux critères : notre modèle KNN réunit les clients qui ont un comportement proche.">
            <NeighborGroups {...voisinage} />
          </Section>
        )}

        <div className="grid items-start gap-5 xl:grid-cols-[1.35fr_1fr]">
          <Section title="Inscriptions et connexions" hint="Évolution quotidienne sur la période récente." className="min-w-0">
            <GroupedBars
              data={timeline}
              series={[
                { key: "signups", label: "Inscriptions", color: SIGNUP_COLOR },
                { key: "logins", label: "Connexions", color: LOGIN_COLOR },
              ]}
              gap={timeline.length > 14 ? "gap-[2px]" : "gap-3"}
              showLabel={(i) => i % Math.ceil(timeline.length / 7) === 0}
              ariaLabel="Inscriptions et connexions"
            />
          </Section>

          <Section title="Statut des comptes" hint="Répartition entre comptes actifs, suspendus, bannis et désactivés.">
            <ul className="flex flex-col gap-4">
              {breakdown.status.map((s, i) => (
                <HBar key={s.label} label={s.label} value={s.count} max={maxStatus} strong={i === 0} />
              ))}
            </ul>
          </Section>
        </div>

        <Section title="Quand les utilisateurs se connectent" hint="Plus la case est foncée, plus il y a de connexions à ce créneau.">
          <Heatmap data={heatmap} days={days} />
        </Section>

        <div className="grid items-start gap-5 md:grid-cols-2 xl:grid-cols-3">
          <Section title="Rôles" hint="Citoyens et administrateurs.">
            <ul className="flex flex-col gap-4">
              {breakdown.roles.map((r, i) => (
                <HBar key={r.label} label={r.label} value={r.count} max={maxRole} strong={i === 0} />
              ))}
            </ul>
          </Section>

          <Section title="Sécurité & Face ID" hint="Adoption de la reconnaissance faciale.">
            <ul className="flex flex-col gap-4">
              {breakdown.security.map((s, i) => (
                <HBar key={s.label} label={s.label} value={s.count} max={maxSec} strong={i === 0} />
              ))}
            </ul>
          </Section>

          <Section title="Villes / Communes" hint="Top 6 des villes renseignées.">
            <ul className="flex flex-col gap-4">
              {cities.map((c, i) => (
                <HBar key={c.label} label={c.label} value={c.count} max={maxCity} strong={i === 0} />
              ))}
            </ul>
          </Section>
        </div>

        {segments && (
          <Section title="Profils de citoyens" hint={`Groupes trouvés par notre modèle K-Means d'après l'activité des 90 derniers jours (${segments.total} citoyen${segments.total > 1 ? "s" : ""}).`}>
            <ul className="grid gap-x-8 gap-y-6 md:grid-cols-2">
              {segments.groupes.map((g) => (
                <li key={g.label}>
                  <ul>
                    <HBar label={g.label} value={g.count} max={Math.max(1, segments.total)} sub={g.description} />
                  </ul>
                  {g.membres.length > 0 && (
                    <p className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-xs print:hidden">
                      {g.membres.map((m) => (
                        <Link key={m.id} href={m.url} className="font-semibold text-green hover:underline">{m.name}</Link>
                      ))}
                      {g.count > g.membres.length && <span className="text-muted">+ {g.count - g.membres.length}</span>}
                    </p>
                  )}
                </li>
              ))}
            </ul>
            {segments.simule && <p className="mt-6 rounded-2xl bg-pale px-4 py-3 text-xs text-muted">Modèle entraîné sur des données simulées.</p>}
          </Section>
        )}

        <Section title="Utilisateurs les plus actifs" hint="Classement par nombre de connexions enregistrées.">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-line text-xs tracking-wide text-muted uppercase">
                  <th className="py-2.5 pr-4 font-semibold">Utilisateur</th>
                  <th className="px-4 py-2.5 font-semibold">E-mail</th>
                  <th className="px-4 py-2.5 text-right font-semibold">Connexions</th>
                  <th className="py-2.5 pl-4 text-right font-semibold">Dernière connexion</th>
                </tr>
              </thead>
              <tbody>
                {top_users.map((u) => (
                  <tr key={u.id} className="border-b border-line/60 last:border-0">
                    <td className="py-3 pr-4">
                      <Link href={u.detail_url} className="flex items-center gap-3 hover:underline">
                        <Avatar initials={u.name.slice(0, 2).toUpperCase()} className="size-8 text-[11px]" />
                        <span>
                          <b className="font-semibold">{u.name}</b>{" "}
                          <span className="text-xs text-muted">@{u.username}</span>
                        </span>
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-muted">{u.email || "—"}</td>
                    <td className="px-4 py-3 text-right font-semibold tabular-nums">{u.connections}</td>
                    <td className="py-3 pl-4 text-right text-muted">{u.last_login ? fmtShort(u.last_login) : "Jamais"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      </div>
    </>
  );
}

UsersStats.layout = adminLayout;
