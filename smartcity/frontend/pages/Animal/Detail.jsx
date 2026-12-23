// Page d'un animal : photo, carte, infos. Animal en difficulté : suivi (Signalé → Pris en charge → Résolu),
// résultat, messages de la ville et panneau de gestion pour l'administration. Observation : simple partage.
import { isValidElement, lazy, Suspense, useState } from "react";
import { Head, Link, router, usePage } from "@inertiajs/react";
import { ArrowLeft, Ban, CalendarClock, CheckCircle2, Clock3, Hash, HandHeart, LoaderCircle, MapPin, MessageCircle, MessageSquareText, PawPrint, Pencil, Send, ShieldCheck, Sparkles, Star, Trash2, UserRound, Users } from "lucide-react";
import DjangoForm from "../../components/DjangoForm";
import { ResultatOrientation, SuggereIA, UrgenceIABadge } from "../../components/OrientationIA";
import ProgressStepper from "../../components/ProgressStepper";
import VolunteerAction from "../../components/VolunteerAction";
import { adminLayout, appLayout } from "../../layouts/AppShell";
import { ANIMAL_ICONS, Avatar, Badge, Btn, Card, STATUS_TONE, animalColor, cn, fmtDateTime, fmtRelative } from "../../lib/ui";
import { CaseBadge, SeenButton } from "./List";

const ReportMap = lazy(() => import("../../components/ReportMap"));
const PRIORITY_TONE = { basse: "muted", moyenne: "amber", urgente: "coral" };
const ROLE_TONE = { admin: "ink", partenaire: "green", auteur: "lime" };

function starsText(n) {
  return "★".repeat(n) + "☆".repeat(Math.max(0, 5 - n));
}

function PartnerRatingCard({ rating }) {
  if (!rating?.eligible) return null;
  const existing = rating.existing;
  const [editing, setEditing] = useState(!existing && rating.can_rate);
  const [note, setNote] = useState(existing?.note || 0);
  const [hover, setHover] = useState(0);
  const [commentaire, setCommentaire] = useState(existing?.comment || "");
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  if (!rating.can_rate && !existing) return null;

  const submit = (e) => {
    e.preventDefault();
    if (note < 1 || note > 5 || busy) return;
    router.post(
      rating.url,
      { note, commentaire: commentaire.trim(), next: window.location.pathname },
      {
        forceFormData: true,
        preserveScroll: true,
        onStart: () => setBusy(true),
        onFinish: () => setBusy(false),
        onSuccess: () => setEditing(false),
      },
    );
  };

  const remove = () => {
    if (!existing?.delete_url || busy) return;
    router.post(
      existing.delete_url,
      { next: window.location.pathname },
      {
        forceFormData: true,
        preserveScroll: true,
        onStart: () => setBusy(true),
        onFinish: () => {
          setBusy(false);
          setConfirmDelete(false);
        },
      },
    );
  };

  const shownStars = hover || note;

  return (
    <Card className="p-6 sm:p-7">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 font-serif text-2xl">
          <Star className="size-5 text-[#d99a16]" />
          {rating.can_rate ? "Notez l'intervention" : "Avis sur l'intervention"}
        </h2>
        {rating.partner && <Badge tone="ink">{rating.partner}</Badge>}
      </div>

      {rating.can_rate && (editing || !existing) ? (
        <form onSubmit={submit} className="mt-4 flex flex-col gap-3">
          <div>
            <p className="mb-2 text-xs font-semibold text-muted">Votre note (1 à 5 étoiles)</p>
            <div className="flex items-center gap-1.5" role="radiogroup" aria-label="Note de l'intervention">
              {[1, 2, 3, 4, 5].map((v) => (
                <button
                  key={v}
                  type="button"
                  role="radio"
                  aria-checked={note === v}
                  aria-label={`${v} étoile${v > 1 ? "s" : ""}`}
                  onMouseEnter={() => setHover(v)}
                  onMouseLeave={() => setHover(0)}
                  onClick={() => setNote(v)}
                  className="cursor-pointer rounded-xl p-1.5 transition hover:scale-110"
                >
                  <Star className={cn("size-7 transition", v <= shownStars ? "fill-[#d99a16] text-[#d99a16]" : "text-line")} />
                </button>
              ))}
              {shownStars > 0 && <span className="ml-2 text-sm font-semibold text-ink">{shownStars}/5</span>}
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between gap-2">
              <label htmlFor="rating-comment" className="text-xs font-semibold text-muted">
                Commentaire (facultatif)
              </label>
              <span className="text-[11px] text-muted tabular-nums">{commentaire.length}/300</span>
            </div>
            <textarea
              id="rating-comment"
              rows={2}
              maxLength={300}
              value={commentaire}
              onChange={(e) => setCommentaire(e.target.value)}
              placeholder="Précisez comment s'est passée la prise en charge…"
              className="mt-1.5 w-full resize-y rounded-2xl border border-line bg-paper px-3.5 py-2.5 text-sm outline-none transition focus:border-green focus:ring-4 focus:ring-green/10"
            />
          </div>

          <div className="flex flex-wrap justify-end gap-2">
            {existing && (
              <Btn variant="ghost" size="sm" onClick={() => (setNote(existing.note), setCommentaire(existing.comment || ""), setEditing(false))}>
                Annuler
              </Btn>
            )}
            <Btn type="submit" size="sm" disabled={busy || note < 1}>
              {busy && <LoaderCircle className="size-3.5 animate-spin" />}
              Envoyer
            </Btn>
          </div>
        </form>
      ) : existing ? (
        <div className="mt-4 rounded-2xl border border-line bg-pale/60 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-base font-semibold text-ink">
              {rating.can_rate ? "Votre note : " : `Note de ${existing.author} : `}
              <span className="tracking-wider text-[#d99a16]">{starsText(existing.note)}</span>
              <span className="ml-1.5 text-xs text-muted">({existing.note}/5)</span>
            </p>
            <div className="flex items-center gap-2">
              {rating.can_rate && (
                <Btn
                  variant="ghost"
                  size="sm"
                  icon={Pencil}
                  onClick={() => {
                    setNote(existing.note);
                    setCommentaire(existing.comment || "");
                    setEditing(true);
                  }}
                >
                  Modifier
                </Btn>
              )}
              {existing.can_delete &&
                (confirmDelete ? (
                  <span className="flex items-center gap-1.5 text-xs">
                    <Btn size="sm" variant="ghost" onClick={() => setConfirmDelete(false)}>
                      Non
                    </Btn>
                    <Btn size="sm" variant="danger" onClick={remove} disabled={busy}>
                      Oui, supprimer
                    </Btn>
                  </span>
                ) : (
                  <Btn variant="danger" size="sm" icon={Trash2} onClick={() => setConfirmDelete(true)}>
                    Supprimer
                  </Btn>
                ))}
            </div>
          </div>
          {existing.comment && <p className="mt-2 text-sm text-ink/85">« {existing.comment} »</p>}
          {existing.date && <p className="mt-1.5 text-xs text-muted">Enregistrée {fmtRelative(existing.date)}</p>}
        </div>
      ) : null}
    </Card>
  );
}

function DiscussionCard({ comments, canComment, disabledReason, commentUrl }) {
  const { auth, urls } = usePage().props;
  const [contenu, setContenu] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmId, setConfirmId] = useState(null);

  const submit = (e) => {
    e.preventDefault();
    const cleaned = contenu.trim();
    if (!cleaned || busy) return;
    router.post(
      commentUrl,
      { contenu: cleaned, next: window.location.pathname },
      {
        forceFormData: true,
        preserveScroll: true,
        onStart: () => setBusy(true),
        onFinish: () => setBusy(false),
        onSuccess: () => setContenu(""),
      },
    );
  };

  const remove = (c) => {
    router.post(
      c.delete_url,
      { next: window.location.pathname },
      {
        forceFormData: true,
        preserveScroll: true,
        onStart: () => setBusy(true),
        onFinish: () => {
          setBusy(false);
          setConfirmId(null);
        },
      },
    );
  };

  return (
    <Card className="p-6 sm:p-7">
      <div className="flex items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 font-serif text-2xl">
          <MessageCircle className="size-5 text-green" /> Discussion
        </h2>
        <Badge tone="muted">{comments.length} message{comments.length > 1 ? "s" : ""}</Badge>
      </div>

      {comments.length === 0 ? (
        <p className="mt-3 text-sm text-muted">Aucun commentaire pour le moment. Partagez une précision utile !</p>
      ) : (
        <ul className="mt-4 flex flex-col gap-3">
          {comments.map((c) => (
            <li key={c.id} className="flex items-start gap-3 rounded-2xl border border-line bg-pale/50 p-3.5">
              <Avatar initials={c.initials} className="size-9 text-xs" />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="text-sm font-semibold text-ink">{c.author}</span>
                    {c.role_label && <Badge tone={ROLE_TONE[c.role] || "muted"}>{c.role_label}</Badge>}
                    <span className="text-xs text-muted">· {fmtRelative(c.date)}</span>
                  </div>
                  {c.can_delete &&
                    (confirmId === c.id ? (
                      <span className="flex items-center gap-1.5 text-xs">
                        <button type="button" onClick={() => setConfirmId(null)} className="cursor-pointer rounded-full px-2 py-0.5 text-muted hover:bg-paper">
                          Non
                        </button>
                        <button type="button" disabled={busy} onClick={() => remove(c)} className="cursor-pointer rounded-full bg-coral/20 px-2.5 py-0.5 font-semibold text-[#b4532f] hover:bg-coral/30">
                          Supprimer
                        </button>
                      </span>
                    ) : (
                      <button
                        type="button"
                        aria-label="Supprimer ce commentaire"
                        onClick={() => setConfirmId(c.id)}
                        className="cursor-pointer rounded-full p-1.5 text-muted transition hover:bg-coral/10 hover:text-[#b4532f]"
                      >
                        <Trash2 className="size-3.5" />
                      </button>
                    ))}
                </div>
                <p className="mt-1.5 text-sm leading-relaxed whitespace-pre-line break-words text-ink/90">{c.content}</p>
              </div>
            </li>
          ))}
        </ul>
      )}

      {canComment ? (
        <form onSubmit={submit} className="mt-5 border-t border-line pt-4">
          <div className="flex items-center justify-between gap-2">
            <label htmlFor="comment-input" className="text-xs font-semibold text-muted">
              Ajouter un commentaire
            </label>
            <span className="text-[11px] text-muted tabular-nums">{contenu.length}/500</span>
          </div>
          <textarea
            id="comment-input"
            rows={2}
            maxLength={500}
            value={contenu}
            onChange={(e) => setContenu(e.target.value)}
            placeholder="Ex. Je viens de le voir près du portail, il est toujours là…"
            className="mt-2 w-full resize-y rounded-2xl border border-line bg-paper px-3.5 py-2.5 text-sm outline-none transition focus:border-green focus:ring-4 focus:ring-green/10"
          />
          <div className="mt-2.5 flex justify-end">
            <Btn type="submit" size="sm" icon={busy ? LoaderCircle : Send} disabled={busy || !contenu.trim()}>
              Envoyer
            </Btn>
          </div>
        </form>
      ) : (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-pale px-4 py-3 text-xs text-muted">
          <span>{disabledReason || "Commentaires fermés."}</span>
          {!auth.user && (
            <Link href={`${urls.login}?next=${encodeURIComponent(window.location.pathname)}`} className="font-semibold text-green hover:underline">
              Se connecter
            </Link>
          )}
        </div>
      )}
    </Card>
  );
}

function OrientationIACard({ ia }) {
  if (!ia) return null;

  // Vue simplifiée pour le citoyen auteur du signalement
  if (!ia.complet) {
    if (!ia.orientation) return null;
    return (
      <Card className="p-6 sm:p-7">
        <div className="mb-4 flex items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 font-serif text-2xl">
            <Sparkles className="size-5 text-green" /> Orientation IA
          </h2>
        </div>
        <ResultatOrientation result={{ ...ia.orientation, avertissement: ia.avertissement }} compact />
      </Card>
    );
  }

  // Vue complète pour l'administration
  const detailsBloc = (
    <div className="mt-4 flex flex-col gap-3 border-t border-ink/10 pt-4 text-sm">
      {ia.symptomes?.length > 0 && (
        <div>
          <p className="text-xs font-semibold text-muted">Symptômes cochés</p>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {ia.symptomes.map((s) => (
              <span key={s} className="rounded-full bg-paper/80 px-2.5 py-0.5 text-xs font-medium text-ink">
                {s}
              </span>
            ))}
          </div>
          {(ia.age || ia.duree_jours != null) && (
            <p className="mt-1.5 text-xs text-muted">
              {ia.age && <>Âge : <b className="text-ink">{ia.age}</b></>}
              {ia.age && ia.duree_jours != null && " · "}
              {ia.duree_jours != null && <>Durée : <b className="text-ink">{ia.duree_jours} j</b></>}
            </p>
          )}
        </div>
      )}

      {ia.espece_ia && (
        <div className="rounded-2xl bg-paper/80 px-4 py-3">
          <p className="text-xs font-semibold text-muted">Reconnaissance photo</p>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-sm">
            <span>
              IA : <b>{ia.espece_ia.label}</b> ({ia.espece_ia.confiance} %)
            </span>
            <span className="text-muted">vs</span>
            <span>
              Citoyen : <b>{ia.espece_finale}</b>
            </span>
            {ia.concordance != null && (
              <Badge tone={ia.concordance ? "green" : "amber"}>
                {ia.concordance ? (
                  <>
                    <CheckCircle2 className="size-3" /> Concordant
                  </>
                ) : (
                  "Corrigé par le citoyen"
                )}
              </Badge>
            )}
          </div>
          {ia.top3?.length > 1 && (
            <p className="mt-1.5 text-xs text-muted">
              Top 3 : {ia.top3.map((t) => `${t.label} (${t.probabilite} %)`).join(" · ")}
            </p>
          )}
        </div>
      )}

      {ia.version_regles && <p className="text-[11px] text-muted">Règles : {ia.version_regles}</p>}
    </div>
  );

  return (
    <Card className="p-6 sm:p-7">
      <div className="mb-4 flex items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 font-serif text-2xl">
          <Sparkles className="size-5 text-green" /> Orientation IA
        </h2>
        {!ia.orientation && <SuggereIA />}
      </div>
      {ia.orientation ? (
        <ResultatOrientation
          result={{ ...ia.orientation, pistes: ia.pistes, avertissement: ia.avertissement }}
          extra={detailsBloc}
        />
      ) : (
        <div>
          {detailsBloc}
          <p className="mt-3 text-xs text-muted">{ia.avertissement}</p>
        </div>
      )}
    </Card>
  );
}

export default function AnimalDetail({
  item: a,
  steps,
  messages,
  comments = [],
  can_comment = false,
  comment_disabled_reason = "",
  comment_url = "",
  rating = null,
  ia = null,
  can_edit,
  can_delete,
  can_support,
  edit_url,
  delete_url,
  list_url,
  manage,
}) {
  const Icon = ANIMAL_ICONS[a.animal] || PawPrint;
  const [confirm, setConfirm] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const remove = () => router.post(delete_url, {}, { onStart: () => setDeleting(true), onFinish: () => setDeleting(false) });

  return (
    <>
      <Head title={a.title} />
      <Link href={list_url} className="mb-5 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-muted hover:bg-mint hover:text-ink">
        <ArrowLeft className="size-4" /> Animaux
      </Link>

      <header className="mb-7 flex flex-wrap items-end justify-between gap-5">
        <div className="flex items-start gap-4">
          <span className="mt-1 hidden size-14 shrink-0 place-items-center rounded-2xl text-paper sm:grid" style={{ background: animalColor(a) }}>
            <Icon className="size-7" />
          </span>
          <div>
            <div className="mb-2 flex flex-wrap items-center gap-1.5">
              <CaseBadge a={a} />
              {a.urgent && <Badge tone={STATUS_TONE[a.status]} dot>{a.status_label}</Badge>}
              {a.urgent && !["resolu", "rejete"].includes(a.status) && <Badge tone={PRIORITY_TONE[a.priority]}>Priorité {a.priority_label.toLowerCase()}</Badge>}
              {a.ia_urgency && <UrgenceIABadge urgence={a.ia_urgency} />}
              {a.partner && a.urgent && (
                <Badge tone="ink">
                  <HandHeart className="size-3" /> {a.partner}
                </Badge>
              )}
              {a.volunteer_count > 0 && (
                <Badge tone="lime">
                  <Users className="size-3" /> {a.volunteer_count} volontaire{a.volunteer_count > 1 ? "s" : ""} en route
                </Badge>
              )}
            </div>
            <h1 className="font-serif text-4xl leading-[1.05] font-medium tracking-tight sm:text-5xl">{a.title}</h1>
            <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
              <span className="flex items-center gap-1.5">
                <UserRound className="size-3.5" /> {a.mine ? "Vous" : a.author}
              </span>
              <span className="flex items-center gap-1.5">
                <Clock3 className="size-3.5" /> vu {fmtRelative(a.seen_at)}
              </span>
              {a.address && (
                <span className="flex items-center gap-1.5">
                  <MapPin className="size-3.5" /> {a.address}
                </span>
              )}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {can_support && <SeenButton a={a} size="lg" />}
          {!can_support && a.urgent && a.supports > 0 && (
            <span className="rounded-full bg-mint px-4 py-2.5 text-sm font-semibold text-green">
              Vu aussi par {a.supports} citoyen{a.supports > 1 ? "s" : ""}
            </span>
          )}
          {can_edit && (
            <Btn href={edit_url} variant="ghost" icon={Pencil}>
              Modifier
            </Btn>
          )}
          {can_delete &&
            (confirm ? (
              <span className="flex items-center gap-2 rounded-full border border-coral/40 bg-coral/10 py-1 pr-1 pl-4 text-sm">
                Supprimer ?
                <Btn size="sm" variant="ghost" onClick={() => setConfirm(false)} disabled={deleting}>
                  Non
                </Btn>
                <Btn size="sm" variant="danger" onClick={remove} disabled={deleting}>
                  {deleting && <LoaderCircle className="size-3.5 animate-spin" />} Oui, supprimer
                </Btn>
              </span>
            ) : (
              <Btn variant="danger" icon={Trash2} onClick={() => setConfirm(true)}>
                Supprimer
              </Btn>
            ))}
        </div>
      </header>

      {a.status === "rejete" && (
        <div className="mb-5 flex items-start gap-3 rounded-2xl border border-line bg-ink/5 p-4 text-sm">
          <Ban className="mt-0.5 size-4 shrink-0 text-muted" />
          <p>Ce signalement a été rejeté par la ville. Le motif est indiqué dans les messages ci-dessous.</p>
        </div>
      )}
      {a.status === "resolu" && a.result_label && (
        <div className="mb-5 flex items-center gap-3 rounded-2xl bg-mint p-4 text-sm text-green">
          <HandHeart className="size-5 shrink-0" />
          <p>
            <b>Résultat : {a.result_label}.</b> Merci pour votre signalement !
          </p>
        </div>
      )}

      <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[1.4fr_1fr]">
        <div className="flex flex-col gap-5">
          {a.photo && (
            <figure className="overflow-hidden rounded-[1.75rem] border border-line">
              <img src={a.photo} alt={`Photo : ${a.title}`} className="max-h-[28rem] w-full object-cover" />
            </figure>
          )}
          <Card className="p-6 sm:p-7">
            <div className="grid gap-3 sm:grid-cols-3">
              {[
                [Icon, "Animal", a.animal_label],
                [Hash, "Nombre", a.count],
                [CalendarClock, "Vu le", fmtDateTime(a.seen_at)],
              ].map(([I, label, value]) => (
                <div key={label} className="flex items-center gap-3 rounded-2xl bg-pale p-3">
                  <I className="size-5 shrink-0 text-green" />
                  <div className="min-w-0">
                    <p className="text-xs text-muted">{label}</p>
                    <p className="truncate font-semibold first-letter:uppercase">{value}</p>
                  </div>
                </div>
              ))}
            </div>
            {a.description && <p className="mt-5 leading-relaxed whitespace-pre-line text-ink/85">{a.description}</p>}
          </Card>
          {a.lat != null && (
            <div className="overflow-hidden rounded-[1.75rem] border border-line bg-paper p-2">
              <Suspense fallback={<div className="h-72 animate-pulse rounded-[1.4rem] bg-pale" />}>
                <ReportMap reports={[a]} selectedId={a.id} iconFor={(x) => ANIMAL_ICONS[x.animal]} colorFor={animalColor} label="Lieu de l'animal" className="h-72 rounded-[1.4rem]" />
              </Suspense>
            </div>
          )}
          <DiscussionCard
            comments={comments}
            canComment={can_comment}
            disabledReason={comment_disabled_reason}
            commentUrl={comment_url}
          />
        </div>

        <div className="flex flex-col gap-5 lg:sticky lg:top-6">
          <OrientationIACard ia={ia} />
          {a.urgent ? (
            <>
              <Card className="p-6 sm:p-7">
                <h2 className="mb-5 font-serif text-2xl">Progression</h2>
                <ProgressStepper stepper={a.stepper} />
              </Card>
              <PartnerRatingCard rating={rating} />
              <Card className="p-6 sm:p-7">
                <div className="flex items-center justify-between gap-3">
                  <h2 className="flex items-center gap-2 font-serif text-2xl">
                    <Users className="size-5 text-green" /> Volontaires
                  </h2>
                  <Badge tone={a.volunteer_count > 0 ? "lime" : "muted"}>
                    {a.volunteer_count}/{a.volunteer_max || 3} en route
                  </Badge>
                </div>
                {a.can_volunteer && (
                  <div className="mt-4 rounded-2xl bg-pale p-4">
                    <VolunteerAction a={a} size="lg" withMessage />
                  </div>
                )}
                {!a.volunteers || a.volunteers.length === 0 ? (
                  <p className="mt-3 text-sm text-muted">Aucun volontaire pour le moment.</p>
                ) : (
                  <ul className="mt-4 flex flex-col gap-2.5">
                    {a.volunteers.map((v) => (
                      <li key={v.id} className="flex items-start justify-between gap-3 rounded-2xl border border-line bg-paper p-3.5">
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-sm font-semibold">{v.name}</span>
                            <Badge tone={v.status === "en_route" ? "lime" : "muted"}>{v.status_label}</Badge>
                          </div>
                          <p className="mt-0.5 text-xs text-muted">
                            Engagé {fmtRelative(v.since)}
                            {v.duration ? ` (${v.duration})` : ""}
                          </p>
                          {v.message && <p className="mt-1.5 text-sm text-ink/90">« {v.message} »</p>}
                        </div>
                        {v.can_finish && !(a.can_volunteer && v.mine) && (
                          <Btn
                            size="sm"
                            variant={manage ? "danger" : "ghost"}
                            onClick={() => router.post(v.finish_url, { next: window.location.pathname }, { forceFormData: true, preserveScroll: true })}
                          >
                            {manage ? "Retirer" : "J'ai terminé"}
                          </Btn>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
              <Card className="p-6 sm:p-7">
                <h2 className="flex items-center gap-2 font-serif text-2xl">
                  <MessageSquareText className="size-5 text-green" /> Messages de la ville
                </h2>
                {messages.length === 0 ? (
                  <p className="mt-3 text-sm text-muted">Aucun message pour le moment. Vous serez informé ici de l'intervention.</p>
                ) : (
                  <ul className="mt-4 flex flex-col gap-3">
                    {messages.map((m) => (
                      <li key={m.id} className={cn("rounded-2xl p-4", m.kind === "team" ? "border border-line" : "bg-pale")}>
                        <p className="flex items-start gap-2 text-[15px]">
                          {m.kind === "team" && <HandHeart className="mt-0.5 size-4 shrink-0 text-green" />}
                          {m.text}
                        </p>
                        <p className="mt-2 text-xs text-muted">
                          Administration · {m.status_label} · {fmtRelative(m.date)}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
              {can_edit && <p className="px-2 text-xs text-muted">Vous pouvez modifier ou supprimer ce signalement tant qu'il n'est pas pris en charge.</p>}
            </>
          ) : (
            <Card className="p-6 sm:p-7">
              <h2 className="font-serif text-2xl">Observation</h2>
              <p className="mt-2 text-sm text-muted">Un animal vu en ville, partagé pour le plaisir et pour mieux connaître la nature de My City. Aucune intervention n'est nécessaire.</p>
            </Card>
          )}
        </div>
      </div>

      {manage && (
        <section className="grain relative mt-8 overflow-hidden rounded-[1.75rem] bg-deep p-6 text-paper sm:p-8">
          <div aria-hidden="true" className="absolute -top-24 -right-24 size-72 rounded-full bg-green/40 blur-3xl" />
          <div className="relative">
            <h2 className="flex items-center gap-2.5 font-serif text-3xl">
              <ShieldCheck className="size-6 text-lime" /> Gestion du signalement
            </h2>
            <p className="mt-1 mb-6 text-sm text-paper/60">Statut, priorité, partenaire et message au citoyen. Pour rejeter (faux, hors sujet), choisissez « Rejeté » et expliquez le motif. Une fois résolu, indiquez le résultat.</p>
            <div className="rounded-[1.5rem] bg-paper p-5 text-ink sm:p-6">
              <DjangoForm key={a.updated} form={manage.form} action={manage.url} submitLabel="Mettre à jour" columns={2} wide={["partenaire", "resultat"]} placeholders={{ commentaire: "Ex. Le vétérinaire passe cet après-midi." }} />
            </div>
          </div>
        </section>
      )}
    </>
  );
}

// Inertia appelle cette fonction avec les données de la page, puis avec la page elle-même.
AnimalDetail.layout = (page) => {
  const props = isValidElement(page) ? page.props : page;
  return props?.manage || props?.list_url?.includes("/gestion/") ? adminLayout(page) : appLayout(page);
};
