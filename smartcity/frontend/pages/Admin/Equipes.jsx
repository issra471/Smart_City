// Équipes d'intervention : chaque équipe traite des catégories ; les nouveaux signalements lui sont confiés automatiquement.
import { useState } from "react";
import { Head, Link, router } from "@inertiajs/react";
import { AlertTriangle, Award, ChevronDown, ChevronUp, HardHat, LoaderCircle, PawPrint, Pencil, Phone, Plus, Star, Trash2, UserRound } from "lucide-react";
import { adminLayout } from "../../layouts/AppShell";
import { Badge, Btn, Card, CASE_ICONS, EmptyState, PageHeader, REPORT_ICONS, fmtRelative } from "../../lib/ui";

/** Textes par défaut (équipes d'intervention). La page des partenaires (animaux) envoie les siens. */
export const TEAM_TEXTS = {
  title: "Équipes d'intervention",
  subtitle: "Chaque nouveau signalement est confié automatiquement à l'équipe qui traite sa catégorie.",
  new: "Nouvelle équipe",
  create: "Créer l'équipe",
  edit: "Modifier l'équipe",
  name: "Nom de l'équipe",
  name_placeholder: "Ex. Équipe Éclairage",
  categories: "Catégories traitées",
  categories_help: "Les nouveaux signalements de ces catégories seront confiés à cette équipe.",
  empty: "Aucune équipe",
  empty_text: "Créez une équipe par type de problème (éclairage, voirie, eau…).",
  uncovered: "Aucune équipe ne traite",
  uncovered_end: "Ces signalements arriveront « sans équipe » et devront être affectés à la main.",
  delete: "Supprimer l'équipe",
  back: "Équipes",
  reports: "Signalements",
  aside_title: "Affectation",
  aside_text: "Quand un citoyen signale un problème, il est confié à l'équipe qui traite sa catégorie. Vous pouvez toujours changer d'équipe depuis le tableau de gestion.",
  icon: "hardhat",
};
export const TEAM_ICON = { hardhat: HardHat, paw: PawPrint };
/** Icône d'une catégorie (signalement) ou d'un cas (animal). */
export const categoryIcon = (v) => REPORT_ICONS[v] || CASE_ICONS[v];


const fmtAvg = (n) => (n == null ? "" : String(n).replace(".", ","));

function TeamCard({ t, T, showRatings }) {
  const TeamIcon = TEAM_ICON[T.icon] || HardHat;
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [showReviews, setShowReviews] = useState(false);
  const remove = () => router.post(t.delete_url, {}, { onStart: () => setBusy(true), onFinish: () => setBusy(false) });

  return (
    <Card className="flex flex-col p-6">
      <div className="flex items-start justify-between gap-3">
        <span className="grid size-12 place-items-center rounded-2xl bg-deep text-lime">
          <TeamIcon className="size-6" />
        </span>
        <div className="flex items-center gap-1.5">
          {showRatings && (
            <Badge tone={t.rating_count > 0 ? "amber" : "muted"}>
              <Star className={cnRating(t.rating_count > 0)} />
              {t.rating_count > 0 ? `${fmtAvg(t.rating_avg)} (${t.rating_count} avis)` : "Pas encore noté"}
            </Badge>
          )}
          <Btn href={t.edit_url} variant="ghost" size="sm" icon={Pencil}>
            Modifier
          </Btn>
        </div>
      </div>
      <h2 className="mt-4 font-serif text-2xl leading-tight">{t.name}</h2>
      <div className="mt-2 flex flex-col gap-1 text-sm text-muted">
        {t.manager && (
          <span className="flex items-center gap-2">
            <UserRound className="size-3.5" /> {t.manager}
          </span>
        )}
        {t.phone && (
          <a href={`tel:${t.phone.replace(/\s/g, "")}`} className="flex w-fit items-center gap-2 hover:text-green">
            <Phone className="size-3.5" /> {t.phone}
          </a>
        )}
      </div>
      <div className="mt-4 flex flex-wrap gap-1.5">
        {t.categories.length === 0 && <span className="text-sm text-muted">Aucune catégorie</span>}
        {t.categories.map((c) => {
          const I = categoryIcon(c.value);
          return (
            <span key={c.value} className="flex items-center gap-1.5 rounded-full bg-mint px-3 py-1 text-[13px] font-medium text-green">
              {I && <I className="size-3.5" />} {c.label}
            </span>
          );
        })}
      </div>
      <div className="mt-5 grid grid-cols-2 gap-2 border-t border-line pt-4">
        <div>
          <p className="font-serif text-3xl leading-none">{t.active}</p>
          <p className="mt-1 text-xs text-muted">en cours</p>
        </div>
        <div>
          <p className="font-serif text-3xl leading-none text-green">{t.done}</p>
          <p className="mt-1 text-xs text-muted">résolus</p>
        </div>
      </div>
      {showRatings && t.reviews && t.reviews.length > 0 && (
        <div className="mt-4 border-t border-line pt-3">
          <button
            type="button"
            onClick={() => setShowReviews((v) => !v)}
            className="flex w-full cursor-pointer items-center justify-between text-xs font-semibold text-green hover:underline"
          >
            <span>Derniers avis ({t.reviews.length})</span>
            {showReviews ? <ChevronUp className="size-4" /> : <ChevronDown className="size-4" />}
          </button>
          {showReviews && (
            <ul className="mt-2.5 flex flex-col gap-2">
              {t.reviews.map((rev) => (
                <li key={rev.id} className="rounded-xl bg-pale p-2.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-[#d99a16]">{"★".repeat(rev.note)}{"☆".repeat(5 - rev.note)}</span>
                    <span className="text-[11px] text-muted">{fmtRelative(rev.date)}</span>
                  </div>
                  {rev.comment && <p className="mt-1 text-ink/85">« {rev.comment} »</p>}
                  <div className="mt-1.5 flex items-center justify-between gap-2 text-[11px] text-muted">
                    <Link href={rev.case_url} className="truncate font-medium text-green hover:underline">
                      {rev.author} · {rev.case_title}
                    </Link>
                    <button
                      type="button"
                      onClick={() => router.post(rev.delete_url, { next: window.location.pathname }, { forceFormData: true, preserveScroll: true })}
                      className="cursor-pointer font-semibold text-[#b4532f] hover:underline"
                    >
                      Supprimer
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      <div className="mt-auto pt-5">
        {confirm ? (
          <div className="rounded-2xl border border-coral/40 bg-coral/10 p-3 text-sm">
            <p>{T.delete} ?{t.active > 0 && ` ${t.active} cas en cours resteront sans affectation.`}</p>
            <div className="mt-2 flex justify-end gap-2">
              <Btn size="sm" variant="ghost" onClick={() => setConfirm(false)} disabled={busy}>
                Non
              </Btn>
              <Btn size="sm" variant="danger" onClick={remove} disabled={busy}>
                {busy && <LoaderCircle className="size-3.5 animate-spin" />} Oui, supprimer
              </Btn>
            </div>
          </div>
        ) : (
          <button type="button" onClick={() => setConfirm(true)} className="flex cursor-pointer items-center gap-1.5 text-sm text-muted hover:text-[#b4532f]">
            <Trash2 className="size-3.5" /> {T.delete}
          </button>
        )}
      </div>
    </Card>
  );
}

const cnRating = (active) => (active ? "size-3 fill-[#d99a16] text-[#d99a16]" : "size-3 text-muted");

export default function AdminEquipes({ teams, ranking = [], show_ratings = false, uncovered, create_url, reports_url, texts }) {
  const T = { ...TEAM_TEXTS, ...texts };
  const TeamIcon = TEAM_ICON[T.icon] || HardHat;
  return (
    <>
      <Head title={T.back} />
      <PageHeader eyebrow="Gestion" title={T.title} subtitle={T.subtitle} icon={TeamIcon}>
        <Btn href={reports_url} variant="ghost" size="lg">
          {T.reports}
        </Btn>
        <Btn href={create_url} icon={Plus} size="lg">
          {T.new}
        </Btn>
      </PageHeader>

      {uncovered.length > 0 && (
        <div className="mb-6 flex items-start gap-3 rounded-2xl border border-[#d99a16]/40 bg-[#f4c95d]/15 p-4 text-sm">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-[#7a5a10]" />
          <p>
            {T.uncovered} : <b>{uncovered.map((c) => c.label).join(", ")}</b>. {T.uncovered_end}
          </p>
        </div>
      )}

      {show_ratings && ranking.length > 0 && (
        <Card className="mb-6 p-6">
          <div className="mb-4 flex items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 font-serif text-2xl">
              <Award className="size-5 text-green" /> Classement des partenaires par note moyenne
            </h2>
          </div>
          <ol className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {ranking.map((p, idx) => (
              <li key={p.id} className="flex items-center justify-between gap-3 rounded-2xl border border-line bg-pale/60 px-4 py-3">
                <div className="min-w-0">
                  <p className="truncate font-semibold text-ink">
                    <span className="mr-2 text-xs font-bold text-green">#{idx + 1}</span>
                    {p.name}
                  </p>
                  <p className="text-xs text-muted">{p.done} cas résolu{p.done > 1 ? "s" : ""}</p>
                </div>
                {p.rating_count > 0 ? (
                  <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-[#f4c95d]/30 px-2.5 py-1 text-xs font-bold text-[#7a5a10]">
                    ★ {fmtAvg(p.rating_avg)} ({p.rating_count})
                  </span>
                ) : (
                  <span className="shrink-0 text-xs text-muted">Pas encore noté</span>
                )}
              </li>
            ))}
          </ol>
        </Card>
      )}

      {teams.length === 0 ? (
        <EmptyState icon={TeamIcon} title={T.empty} text={T.empty_text}>
          <Btn href={create_url} icon={Plus}>
            {T.new}
          </Btn>
        </EmptyState>
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {teams.map((t) => (
            <TeamCard key={t.id} t={t} T={T} showRatings={show_ratings} />
          ))}
        </div>
      )}
    </>
  );
}

AdminEquipes.layout = adminLayout;
