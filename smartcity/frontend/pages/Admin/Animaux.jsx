// Tableau de gestion des animaux (administration) : carte, file d'attente triée, actions rapides.
import { lazy, Suspense, useMemo, useState } from "react";
import { Head, Link, router } from "@inertiajs/react";
import { AlarmClock, ArrowUpRight, BarChart3, Binoculars, CheckCheck, Flame, HandHeart, Inbox, LoaderCircle, MessageCircle, PawPrint, Search, ShieldAlert, Sparkles, ThumbsUp, UserX, Users, X } from "lucide-react";
import { adminLayout } from "../../layouts/AppShell";
import { UrgenceIABadge } from "../../components/OrientationIA";
import ProgressStepper from "../../components/ProgressStepper";
import { ANIMAL_ICONS, Badge, Btn, Card, Chips, EmptyState, PageHeader, STATUS_TONE, animalColor, cn, fmtRelative } from "../../lib/ui";
import { CaseBadge } from "../Animal/List";

const ReportMap = lazy(() => import("../../components/ReportMap"));
const iconFor = (a) => ANIMAL_ICONS[a.animal] || PawPrint;
const SELECT = "w-full cursor-pointer rounded-xl border border-line bg-paper px-2.5 py-2 text-[13px] font-medium outline-none transition hover:border-ink/30 focus:border-green focus:ring-2 focus:ring-green/15 disabled:opacity-60";

function Quick({ label, value, options, onChange, disabled, empty }) {
  return (
    <label className="min-w-28 flex-1 text-[11px] font-semibold tracking-wide text-muted uppercase">
      {label}
      <select className={cn(SELECT, "mt-1 tracking-normal text-ink normal-case")} value={value ?? ""} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
        {empty && <option value="">{empty}</option>}
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

function Row({ a, rank, selected, onSelect, statuses, priorities, partners, results }) {
  const Icon = iconFor(a);
  const [busy, setBusy] = useState(false);
  const update = (field, value) => router.post(a.quick_url, { [field]: value, next: window.location.pathname }, { forceFormData: true, preserveScroll: true, preserveState: true, onStart: () => setBusy(true), onFinish: () => setBusy(false) });
  const done = ["resolu", "rejete"].includes(a.status);

  return (
    <article onClick={() => onSelect(a.id)} className={cn("relative cursor-pointer overflow-hidden rounded-[1.5rem] border bg-paper p-4 pl-5 transition hover:shadow-[0_14px_36px_#15362e14]", selected ? "border-deep ring-2 ring-lime" : "border-line", done && "opacity-70")}>
      <i aria-hidden="true" className="absolute inset-y-0 left-0 w-1.5" style={{ background: animalColor(a) }} />
      <div className="flex items-start gap-3">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl text-paper" style={{ background: animalColor(a) }}>
          <Icon className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            {a.urgent && <span className="text-xs font-bold text-muted">#{rank}</span>}
            <CaseBadge a={a} />
            {a.urgent && <Badge tone={STATUS_TONE[a.status] || "muted"} dot>{a.status_label}</Badge>}
            {a.urgent && a.priority === "urgente" && !done && (
              <Badge tone="coral">
                <Flame className="size-3" /> Urgent
              </Badge>
            )}
            {a.ia_urgency && <UrgenceIABadge urgence={a.ia_urgency} />}
            {a.late && (
              <Badge tone="coral">
                <AlarmClock className="size-3" /> +24 h
              </Badge>
            )}
            {a.urgent && !a.partner && !done && <Badge tone="amber">Sans partenaire</Badge>}
            {a.volunteer_count > 0 && (
              <Badge tone="lime">
                <Users className="size-3" /> {a.volunteer_count} volontaire{a.volunteer_count > 1 ? "s" : ""} en route
              </Badge>
            )}
          </div>
          <Link href={a.url} onClick={(e) => e.stopPropagation()} className="mt-1 block truncate font-serif text-xl leading-tight font-medium hover:underline">
            {a.title}
            {a.count > 1 && <span className="ml-1.5 font-sans text-sm text-muted">×{a.count}</span>}
          </Link>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-muted">
            <span>vu {fmtRelative(a.seen_at)}</span>
            {a.urgent && (
              <span className="flex items-center gap-1">
                <ThumbsUp className="size-3" /> {a.supports}
              </span>
            )}
            <span className="flex items-center gap-1" title={`${a.comments_count || 0} commentaire${(a.comments_count || 0) > 1 ? "s" : ""}`}>
              <MessageCircle className="size-3" /> {a.comments_count || 0}
            </span>
            {a.address && <span className="truncate">{a.address}</span>}
          </p>
          <ProgressStepper stepper={a.stepper} compact />
        </div>
        {busy ? (
          <LoaderCircle className="size-4 shrink-0 animate-spin text-muted" />
        ) : (
          <Link href={a.url} onClick={(e) => e.stopPropagation()} aria-label="Ouvrir" className="grid size-8 shrink-0 place-items-center rounded-full text-green hover:bg-mint">
            <ArrowUpRight className="size-4" />
          </Link>
        )}
      </div>
      {a.urgent && a.status !== "rejete" && (
        <div className="mt-3 flex flex-wrap gap-2 border-t border-line pt-3" onClick={(e) => e.stopPropagation()}>
          <Quick label="Statut" value={a.status} options={statuses.filter((s) => s.value !== "rejete")} disabled={busy} onChange={(v) => update("statut", v)} />
          <Quick label="Priorité" value={a.priority} options={priorities} disabled={busy} onChange={(v) => update("priorite", v)} />
          <Quick label="Partenaire" value={a.partner_id} options={partners} disabled={busy} empty="— Aucun —" onChange={(v) => update("partenaire", v)} />
          {a.status === "resolu" && <Quick label="Résultat" value={a.result} options={results} disabled={busy} empty="— À indiquer —" onChange={(v) => update("resultat", v)} />}
        </div>
      )}
      {a.volunteers && a.volunteers.length > 0 && (
        <div className="mt-3 border-t border-line pt-2.5" onClick={(e) => e.stopPropagation()}>
          <p className="mb-1.5 text-[11px] font-semibold tracking-wide text-muted uppercase">Volontaires</p>
          <ul className="flex flex-col gap-1.5">
            {a.volunteers.map((v) => (
              <li key={v.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-pale px-3 py-1.5 text-xs">
                <span className="flex flex-wrap items-center gap-1.5">
                  <b className="font-semibold text-ink">{v.name}</b>
                  <span className="text-muted">· {fmtRelative(v.since)}</span>
                  <Badge tone={v.status === "en_route" ? "lime" : "muted"}>{v.status_label}</Badge>
                </span>
                {v.can_finish && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => router.post(v.finish_url, { next: window.location.pathname }, { forceFormData: true, preserveScroll: true, preserveState: true, onStart: () => setBusy(true), onFinish: () => setBusy(false) })}
                    className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-coral/40 bg-paper px-2.5 py-1 text-[11px] font-semibold text-[#b4532f] transition hover:bg-coral/10 disabled:opacity-60"
                  >
                    <X className="size-3" /> Retirer
                  </button>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </article>
  );
}

function QualiteIABlock({ stats }) {
  if (!stats) return null;
  const URGENCE_BAR = {
    surveiller: "bg-green",
    consulter_48h: "bg-[#e0922a]",
    urgence_immediate: "bg-[#d9442f]",
  };
  const totalUrgences = (stats.urgences || []).reduce((acc, u) => acc + (u.total || 0), 0);

  return (
    <Card className="mb-6 p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span className="grid size-10 place-items-center rounded-xl bg-deep text-lime">
            <BarChart3 className="size-5" />
          </span>
          <div>
            <h2 className="font-serif text-2xl leading-tight">Qualité de l'IA</h2>
            <p className="text-xs text-muted">Suivi réel des prédictions d'espèces et des orientations d'urgence</p>
          </div>
        </div>
        <Badge tone="lime">
          <Sparkles className="size-3" /> {stats.predictions} prédiction{stats.predictions > 1 ? "s" : ""}
        </Badge>
      </div>

      {stats.predictions === 0 ? (
        <p className="mt-4 rounded-2xl bg-pale px-4 py-3 text-sm text-muted">
          Aucune prédiction IA enregistrée pour le moment. Les indicateurs apparaîtront dès le premier signalement avec photo ou symptômes.
        </p>
      ) : (
        <div className="mt-5 grid gap-5 lg:grid-cols-3">
          {/* Indicateurs clés */}
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-2xl bg-pale p-3.5">
              <p className="text-xs text-muted">Concordance espèce</p>
              <p className="mt-1 font-serif text-3xl font-medium text-green">
                {stats.taux_global != null ? `${stats.taux_global} %` : "—"}
              </p>
              <p className="mt-0.5 text-[11px] text-muted">
                {stats.concordantes}/{stats.predictions_espece} validée{stats.concordantes > 1 ? "s" : ""}
              </p>
            </div>
            <div className="rounded-2xl bg-pale p-3.5">
              <p className="text-xs text-muted">Corrections citoyens</p>
              <p className="mt-1 font-serif text-3xl font-medium text-ink">{stats.corrections}</p>
              <p className="mt-0.5 text-[11px] text-muted">
                {stats.taux_confiance_elevee != null
                  ? `${stats.taux_confiance_elevee} % si ≥ ${stats.seuil_eleve} %`
                  : `Seuil élevé : ${stats.seuil_eleve} %`}
              </p>
            </div>
            <div className="col-span-2 flex items-center justify-between rounded-2xl border border-line bg-paper px-3.5 py-2.5 text-xs">
              <span className="text-muted">Orientations symptômes</span>
              <span className="font-semibold text-ink">
                {stats.orientations}
                {stats.regles_securite > 0 && (
                  <span className="ml-2 inline-flex items-center gap-1 text-[#b3261e]">
                    <ShieldAlert className="size-3" /> {stats.regles_securite} sécurité
                  </span>
                )}
              </span>
            </div>
          </div>

          {/* Concordance par espèce */}
          <div className="rounded-2xl border border-line bg-paper p-4">
            <p className="text-xs font-semibold tracking-wide text-muted uppercase">Précision par espèce</p>
            {stats.par_espece?.length ? (
              <ul className="mt-3 flex flex-col gap-2.5">
                {stats.par_espece.map((e) => (
                  <li key={e.animal} className="text-sm">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium">{e.label}</span>
                      <span className="text-xs text-muted tabular-nums">
                        {e.corrects}/{e.total} ({e.taux != null ? `${e.taux} %` : "—"})
                      </span>
                    </div>
                    <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-pale">
                      <div className="h-full rounded-full bg-green" style={{ width: `${e.taux || 0}%` }} />
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-3 text-xs text-muted">Aucune prédiction photo pour l'instant.</p>
            )}
          </div>

          {/* Répartition des urgences IA */}
          <div className="rounded-2xl border border-line bg-paper p-4">
            <p className="text-xs font-semibold tracking-wide text-muted uppercase">Urgences suggérées</p>
            <ul className="mt-3 flex flex-col gap-2.5">
              {(stats.urgences || []).map((u) => {
                const pct = totalUrgences ? Math.round((100 * u.total) / totalUrgences) : 0;
                return (
                  <li key={u.value} className="text-sm">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium">{u.label}</span>
                      <span className="text-xs text-muted tabular-nums">
                        {u.total} ({pct} %)
                      </span>
                    </div>
                    <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-pale">
                      <div className={cn("h-full rounded-full", URGENCE_BAR[u.value] || "bg-green")} style={{ width: `${pct}%` }} />
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        </div>
      )}
    </Card>
  );
}

export default function AdminAnimaux({ items, animals, statuses, priorities, results, partners, partners_url, active_volunteers_total = 0, ia_quality = null, ia_urgencies = [] }) {
  const [view, setView] = useState("todo");
  const [partner, setPartner] = useState("");
  const [animal, setAnimal] = useState("");
  const [iaUrgency, setIaUrgency] = useState("");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(null);

  const active = (a) => a.urgent && ["ouvert", "sans_partenaire", "en_cours", "en_soins"].includes(a.status);
  const VIEWS = [
    { value: "todo", label: "À traiter", icon: Inbox, test: active },
    { value: "urgent", label: "Urgents", icon: Flame, test: (a) => active(a) && a.priority === "urgente" },
    { value: "late", label: "En retard (+24 h)", icon: AlarmClock, test: (a) => a.late },
    { value: "nopartner", label: "Sans partenaire", icon: UserX, test: (a) => active(a) && !a.partner_id },
    { value: "done", label: "Terminés", icon: CheckCheck, test: (a) => a.urgent && !active(a) },
    { value: "obs", label: "Observations", icon: Binoculars, test: (a) => !a.urgent },
    { value: "all", label: "Tous", icon: PawPrint, test: () => true },
  ];
  const current = VIEWS.find((v) => v.value === view);
  const count = (v) => items.filter(VIEWS.find((x) => x.value === v).test).length;

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter(
      (a) =>
        current.test(a) &&
        (!partner || (partner === "none" ? !a.partner_id : String(a.partner_id) === partner)) &&
        (!animal || a.animal === animal) &&
        (!iaUrgency || (iaUrgency === "none" ? !a.ia_urgency : a.ia_urgency?.value === iaUrgency)) &&
        (!q || a.title.toLowerCase().includes(q) || (a.address || "").toLowerCase().includes(q)),
    );
  }, [items, view, partner, animal, iaUrgency, query]);

  const tiles = [
    ["todo", count("todo"), "animaux à aider", "#e0603a"],
    ["urgent", count("urgent"), "urgents", "#f0906a"],
    ["late", count("late"), "signalés depuis plus de 24 h", "#f0906a"],
    ["nopartner", count("nopartner"), "sans partenaire", "#d99a16"],
    ["volunteers", active_volunteers_total, "volontaires actifs", "#c8f169"],
  ];

  return (
    <>
      <Head title="Gestion des animaux" />
      <PageHeader eyebrow="Gestion" title="Animaux" subtitle="Les animaux en difficulté d'abord : urgents, puis les plus confirmés par les citoyens, puis les plus anciens." icon={PawPrint}>
        <Btn href={partners_url} icon={HandHeart} size="lg">
          Partenaires
        </Btn>
      </PageHeader>

      <div className="grain relative mb-6 grid grid-cols-2 gap-px overflow-hidden rounded-[1.75rem] bg-deep text-paper lg:grid-cols-5">
        {tiles.map(([v, n, label, color]) => {
          const clickable = v !== "volunteers";
          return (
            <button
              key={v}
              type="button"
              onClick={() => clickable && setView(v)}
              className={cn(
                "relative px-5 py-4 text-left transition",
                clickable ? "cursor-pointer hover:bg-white/5" : "cursor-default",
                clickable && view === v && "bg-white/10",
              )}
            >
              <p className="font-serif text-4xl leading-none font-medium" style={{ color: n ? color : "#c8f169" }}>
                {n}
              </p>
              <p className="mt-1.5 text-sm text-paper/60">{label}</p>
            </button>
          );
        })}
      </div>

      <QualiteIABlock stats={ia_quality} />

      <div className="mb-3">
        <Chips options={VIEWS.map((v) => ({ value: v.value, label: v.label, icon: v.icon, count: count(v.value) }))} value={view} onChange={setView} />
      </div>
      <div className="mb-6 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <select className={cn(SELECT, "rounded-full px-4 py-2.5 text-sm")} value={partner} onChange={(e) => setPartner(e.target.value)} aria-label="Filtrer par partenaire">
          <option value="">Tous les partenaires</option>
          {partners.map((p) => (
            <option key={p.value} value={String(p.value)}>
              {p.label} ({p.active} en cours)
            </option>
          ))}
          <option value="none">Sans partenaire</option>
        </select>
        <select className={cn(SELECT, "rounded-full px-4 py-2.5 text-sm")} value={animal} onChange={(e) => setAnimal(e.target.value)} aria-label="Filtrer par animal">
          <option value="">Tous les animaux</option>
          {animals.map((a) => (
            <option key={a.value} value={a.value}>
              {a.label}
            </option>
          ))}
        </select>
        <select className={cn(SELECT, "rounded-full px-4 py-2.5 text-sm")} value={iaUrgency} onChange={(e) => setIaUrgency(e.target.value)} aria-label="Filtrer par urgence IA">
          <option value="">Toutes urgences IA</option>
          {ia_urgencies.map((u) => (
            <option key={u.value} value={u.value}>
              IA : {u.label}
            </option>
          ))}
          <option value="none">Sans évaluation IA</option>
        </select>
        <label className="relative">
          <Search className="pointer-events-none absolute top-1/2 left-4 size-4 -translate-y-1/2 text-muted" />
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Espèce, rue, quartier…" aria-label="Rechercher" className="w-full rounded-full border border-line bg-paper py-2.5 pr-4 pl-11 text-sm outline-none focus:border-green focus:ring-4 focus:ring-green/10" />
        </label>
      </div>

      <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[1fr_1.15fr]">
        <div className="xl:sticky xl:top-6">
          <div className="overflow-hidden rounded-[1.75rem] border border-line bg-paper p-2">
            <Suspense fallback={<div className="h-[22rem] animate-pulse rounded-[1.4rem] bg-pale xl:h-[38rem]" />}>
              <ReportMap reports={shown} selectedId={selected} onSelect={setSelected} iconFor={iconFor} colorFor={animalColor} label="Carte des animaux" className="h-[22rem] rounded-[1.4rem] xl:h-[38rem]" />
            </Suspense>
          </div>
        </div>
        <div className="flex flex-col gap-3">
          <p className="px-1 text-sm text-muted">
            {shown.length} résultat{shown.length > 1 ? "s" : ""} · {current.label.toLowerCase()}
          </p>
          {shown.length === 0 ? (
            <EmptyState icon={Inbox} title="Rien ici" text={view === "todo" ? "Aucun animal en attente d'aide. Bravo !" : "Rien ne correspond à ces filtres."} />
          ) : (
            shown.map((a, i) => <Row key={a.id} a={a} rank={i + 1} selected={a.id === selected} onSelect={setSelected} statuses={statuses} priorities={priorities} partners={partners} results={results} />)
          )}
        </div>
      </div>
    </>
  );
}

AdminAnimaux.layout = adminLayout;
