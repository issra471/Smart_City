import { lazy, Suspense, useRef, useState } from "react";
import { Head, Link, router, usePage } from "@inertiajs/react";
import {
  Accessibility,
  ArrowLeft,
  Award,
  Baby,
  Backpack,
  CalendarClock,
  CalendarHeart,
  CalendarPlus,
  Camera,
  Check,
  Clock3,
  CloudRain,
  Copy,
  Download,
  Heart,
  Leaf,
  LoaderCircle,
  MapPin,
  MessageSquareHeart,
  PackageCheck,
  Pencil,
  Share2,
  ThumbsUp,
  Trash2,
  UserRound,
  Users,
} from "lucide-react";
import { appLayout } from "../../layouts/AppShell";
import { Badge, Btn, Card, EVENT_COLORS, EVENT_ICONS, STATUS_TONE, cn, fmtDateTime, fmtRelative } from "../../lib/ui";

const ReportMap = lazy(() => import("../../components/ReportMap"));

export default function EvenementDetail({
  event: e,
  absolute_url,
  can_edit,
  can_delete,
  can_participate,
  can_manage_impact,
  can_report_meteo,
  can_post_after,
  can_download_certificat,
  edit_url,
  delete_url,
  impact_url,
  report_meteo_url,
  ajouter_photo_url,
  ajouter_remerciement_url,
  list_url,
  participants_list = [],
  photos = [],
  remerciements = [],
}) {
  const { auth } = usePage().props;
  const Icon = EVENT_ICONS[e.category] || CalendarHeart;
  const [confirm, setConfirm] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [joining, setJoining] = useState(false);
  const [copied, setCopied] = useState(false);

  // Impact form
  const [showImpactForm, setShowImpactForm] = useState(false);
  const [dechetsKg, setDechetsKg] = useState(String(e.dechets_kg || 0));
  const [arbresPlantes, setArbresPlantes] = useState(String(e.arbres_plantes || 0));
  const [personnesSens, setPersonnesSens] = useState(String(e.personnes_sensibilisees || 0));
  const [impactDesc, setImpactDesc] = useState(e.impact_description || "");

  // Report météo
  const [showReportForm, setShowReportForm] = useState(false);
  const [dateRepli, setDateRepli] = useState("");

  // Galerie / Concours photo
  const [photoFile, setPhotoFile] = useState(null);
  const [photoType, setPhotoType] = useState("apres");
  const [photoConcours, setPhotoConcours] = useState(false);
  const photoInput = useRef(null);

  // Mur de remerciements
  const [merciText, setMerciText] = useState("");
  const [busy, setBusy] = useState(false);

  const remove = () => router.post(delete_url, {}, { onStart: () => setDeleting(true), onFinish: () => setDeleting(false) });
  const participate = () => router.post(e.participate_url, {}, { preserveScroll: true, onStart: () => setJoining(true), onFinish: () => setJoining(false) });
  const toggleWaitlist = () => router.post(e.waitlist_url, {}, { preserveScroll: true, onStart: () => setJoining(true), onFinish: () => setJoining(false) });
  const toggleFavori = () => router.post(e.favori_url, {}, { preserveScroll: true });

  const shareUrl = absolute_url || (typeof window !== "undefined" ? window.location.href : e.url);
  const whatsappHref = `https://wa.me/?text=${encodeURIComponent(`Découvrez l'événement « ${e.title} » sur Smart City : ${shareUrl}`)}`;

  function copyLink() {
    navigator.clipboard?.writeText(shareUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  function submitImpact(ev) {
    ev.preventDefault();
    router.post(
      impact_url,
      {
        dechets_kg: dechetsKg,
        arbres_plantes: arbresPlantes,
        personnes_sensibilisees: personnesSens,
        impact_description: impactDesc,
      },
      { forceFormData: true, preserveScroll: true, onStart: () => setBusy(true), onFinish: () => (setBusy(false), setShowImpactForm(false)) },
    );
  }

  function submitReportMeteo(ev) {
    ev.preventDefault();
    router.post(
      report_meteo_url,
      { date_repli: dateRepli },
      { forceFormData: true, preserveScroll: true, onStart: () => setBusy(true), onFinish: () => (setBusy(false), setShowReportForm(false)) },
    );
  }

  function submitPhoto(ev) {
    ev.preventDefault();
    if (!photoFile) return;
    router.post(
      ajouter_photo_url,
      { image: photoFile, type_photo: photoType, est_concours: photoConcours ? "on" : "" },
      {
        forceFormData: true,
        preserveScroll: true,
        onStart: () => setBusy(true),
        onFinish: () => {
          setBusy(false);
          setPhotoFile(null);
          if (photoInput.current) photoInput.current.value = "";
        },
      },
    );
  }

  function submitMerci(ev) {
    ev.preventDefault();
    if (!merciText.trim()) return;
    router.post(
      ajouter_remerciement_url,
      { contenu: merciText.trim() },
      {
        forceFormData: true,
        preserveScroll: true,
        onStart: () => setBusy(true),
        onFinish: () => {
          setBusy(false);
          setMerciText("");
        },
      },
    );
  }

  const hasImpact = e.dechets_kg > 0 || e.arbres_plantes > 0 || e.personnes_sensibilisees > 0 || !!e.impact_description;

  return (
    <>
      <Head title={e.title} />
      <Link href={list_url} className="mb-5 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-muted hover:bg-mint hover:text-ink">
        <ArrowLeft className="size-4" /> Événements
      </Link>

      {/* Bannières modération & report météo */}
      {e.statut_moderation === "pending" && (
        <div className="mb-5 rounded-2xl border border-[#f4c95d]/60 bg-[#f4c95d]/20 px-5 py-4 text-sm text-[#7a5a10]">
          <strong>En attente de validation :</strong> cet événement sera visible au public après approbation par l'administration.
        </div>
      )}
      {e.statut_moderation === "rejected" && (
        <div className="mb-5 rounded-2xl border border-coral/40 bg-coral/15 px-5 py-4 text-sm text-[#b4532f]">
          <strong>Proposition refusée :</strong> {e.motif_refus || "Non précisé."}
        </div>
      )}
      {e.est_reporte && (
        <div className="mb-5 flex flex-wrap items-center gap-3 rounded-2xl border border-[#f4c95d]/60 bg-[#f4c95d]/25 px-5 py-4 text-sm font-medium text-[#7a5a10]">
          <CloudRain className="size-5 shrink-0" />
          <span>
            <strong>Reporté pour cause de pluie</strong> — Nouvelle date : <strong className="capitalize">{fmtDateTime(e.date)}</strong>
          </span>
        </div>
      )}

      {/* En-tête */}
      <header className="mb-7 flex flex-wrap items-end justify-between gap-5">
        <div className="flex items-start gap-4">
          <span className="mt-1 hidden size-14 shrink-0 place-items-center rounded-2xl text-paper sm:grid" style={{ background: EVENT_COLORS[e.status] }}>
            <Icon className="size-7" />
          </span>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={STATUS_TONE[e.status]} dot>{e.status_label}</Badge>
              <Badge tone="muted">{e.category_label}</Badge>
              {e.est_complet && <Badge tone="coral">Complet</Badge>}
              {e.famille_enfants_bienvenus && <Badge tone="green"><Baby className="size-3" /> Famille & enfants</Badge>}
              {e.accessible_pmr && <Badge tone="green"><Accessibility className="size-3" /> Accessible PMR</Badge>}
              {e.mine && <Badge tone="lime">Mon événement</Badge>}
            </div>
            <h1 className="mt-2 font-serif text-4xl leading-[1.08] font-medium sm:text-5xl">{e.title}</h1>
            <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted">
              <span className="flex items-center gap-1.5"><UserRound className="size-4" /> {e.author}</span>
              <span className="flex items-center gap-1.5"><Clock3 className="size-4" /> Publié {fmtRelative(e.created)}</span>
            </p>
          </div>
        </div>

        {/* Boutons d'action principaux */}
        <div className="flex flex-wrap items-center gap-2">
          {auth.user && !auth.user.is_staff && e.statut_moderation === "published" && (
            <Btn onClick={toggleFavori} variant={e.is_favori ? "soft" : "ghost"} icon={Heart}>
              {e.is_favori ? "Dans mes favoris" : "Favori"}
            </Btn>
          )}
          {can_participate && (
            e.participating ? (
              <Btn onClick={participate} variant="primary" size="lg" icon={Users} disabled={joining}>
                {joining && <LoaderCircle className="size-4 animate-spin" />}
                Je participe ✓
              </Btn>
            ) : e.est_complet ? (
              <Btn onClick={toggleWaitlist} variant={e.in_waitlist ? "soft" : "lime"} size="lg" icon={Clock3} disabled={joining}>
                {e.in_waitlist ? "Quitter la liste d'attente" : "Rejoindre la liste d'attente"}
              </Btn>
            ) : (
              <Btn onClick={participate} variant="lime" size="lg" icon={Users} disabled={joining}>
                {joining && <LoaderCircle className="size-4 animate-spin" />}
                Je participe
              </Btn>
            )
          )}
          {can_download_certificat && (
            <Btn href={e.certificat_url} external variant="soft" icon={Award}>
              Télécharger mon certificat
            </Btn>
          )}
          {can_edit && <Btn href={edit_url} variant="ghost" icon={Pencil}>Modifier</Btn>}
          {can_delete && !confirm && <Btn variant="danger" icon={Trash2} onClick={() => setConfirm(true)}>Supprimer</Btn>}
          {confirm && (
            <div className="flex items-center gap-2 rounded-full border border-coral/40 bg-paper px-3 py-1.5">
              <span className="text-xs font-semibold text-[#b4532f]">Supprimer ?</span>
              <Btn size="sm" variant="danger" onClick={remove} disabled={deleting}>Oui</Btn>
              <Btn size="sm" variant="ghost" onClick={() => setConfirm(false)}>Non</Btn>
            </div>
          )}
        </div>
      </header>

      <div className="grid gap-6 lg:grid-cols-[1.5fr_1fr]">
        {/* Colonne gauche */}
        <div className="flex flex-col gap-6">
          {e.image && (
            <div className="relative overflow-hidden rounded-[2rem] border border-line">
              <img src={e.image} alt="" className="max-h-96 w-full object-cover" />
              {e.winner_cover && (
                <span className="absolute top-4 left-4 inline-flex items-center gap-1.5 rounded-full bg-deep/85 px-3 py-1.5 text-xs font-semibold text-lime backdrop-blur">
                  <Award className="size-3.5" /> Photo gagnante du concours
                </span>
              )}
            </div>
          )}

          <Card className="p-6 sm:p-8">
            <h2 className="font-serif text-2xl font-medium">À propos</h2>
            <p className="mt-3 whitespace-pre-line leading-relaxed text-ink/85">{e.description}</p>
          </Card>

          {/* Matériel nécessaire */}
          {(e.materiel_fourni || e.materiel_a_apporter) && (
            <Card className="p-6 sm:p-8">
              <h2 className="mb-4 font-serif text-2xl font-medium">Matériel</h2>
              <div className="grid gap-4 sm:grid-cols-2">
                {e.materiel_fourni && (
                  <div className="rounded-2xl bg-pale/70 p-4">
                    <p className="flex items-center gap-2 text-xs font-semibold tracking-wide text-green uppercase">
                      <PackageCheck className="size-4" /> Fourni par l'organisateur
                    </p>
                    <p className="mt-2 whitespace-pre-line text-sm text-ink/85">{e.materiel_fourni}</p>
                  </div>
                )}
                {e.materiel_a_apporter && (
                  <div className="rounded-2xl bg-pale/70 p-4">
                    <p className="flex items-center gap-2 text-xs font-semibold tracking-wide text-green uppercase">
                      <Backpack className="size-4" /> À apporter
                    </p>
                    <p className="mt-2 whitespace-pre-line text-sm text-ink/85">{e.materiel_a_apporter}</p>
                  </div>
                )}
              </div>
            </Card>
          )}

          {/* Impact de l'événement */}
          {(hasImpact || can_manage_impact) && (
            <Card className="p-6 sm:p-8">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="flex items-center gap-2 font-serif text-2xl font-medium">
                  <Leaf className="size-5 text-green" /> Impact de l'événement
                </h2>
                {can_manage_impact && (
                  <Btn variant="ghost" size="sm" onClick={() => setShowImpactForm((v) => !v)}>
                    {showImpactForm ? "Fermer" : "Saisir / modifier l'impact"}
                  </Btn>
                )}
              </div>

              {hasImpact && (
                <div className="mt-4 grid gap-3 sm:grid-cols-3">
                  <div className="rounded-2xl bg-mint/60 p-4">
                    <p className="font-serif text-3xl font-medium text-green">{e.dechets_kg} kg</p>
                    <p className="text-xs text-muted">déchets collectés</p>
                  </div>
                  <div className="rounded-2xl bg-mint/60 p-4">
                    <p className="font-serif text-3xl font-medium text-green">{e.arbres_plantes}</p>
                    <p className="text-xs text-muted">arbres plantés</p>
                  </div>
                  <div className="rounded-2xl bg-mint/60 p-4">
                    <p className="font-serif text-3xl font-medium text-green">{e.personnes_sensibilisees}</p>
                    <p className="text-xs text-muted">personnes sensibilisées</p>
                  </div>
                </div>
              )}
              {e.impact_description && <p className="mt-3 text-sm text-ink/85">{e.impact_description}</p>}

              {showImpactForm && (
                <form onSubmit={submitImpact} className="mt-4 grid gap-3 border-t border-line pt-4 sm:grid-cols-3">
                  <label className="text-xs font-semibold">
                    Déchets (kg)
                    <input type="number" step="0.1" min="0" value={dechetsKg} onChange={(ev) => setDechetsKg(ev.target.value)} className="mt-1 w-full rounded-xl border border-line bg-paper px-3 py-2 text-sm" />
                  </label>
                  <label className="text-xs font-semibold">
                    Arbres plantés
                    <input type="number" min="0" value={arbresPlantes} onChange={(ev) => setArbresPlantes(ev.target.value)} className="mt-1 w-full rounded-xl border border-line bg-paper px-3 py-2 text-sm" />
                  </label>
                  <label className="text-xs font-semibold">
                    Personnes sensibilisées
                    <input type="number" min="0" value={personnesSens} onChange={(ev) => setPersonnesSens(ev.target.value)} className="mt-1 w-full rounded-xl border border-line bg-paper px-3 py-2 text-sm" />
                  </label>
                  <label className="sm:col-span-3 text-xs font-semibold">
                    Description de l'impact
                    <textarea rows={2} value={impactDesc} onChange={(ev) => setImpactDesc(ev.target.value)} className="mt-1 w-full rounded-xl border border-line bg-paper px-3 py-2 text-sm" />
                  </label>
                  <div className="sm:col-span-3 flex justify-end">
                    <Btn type="submit" size="sm" disabled={busy}>Enregistrer l'impact</Btn>
                  </div>
                </form>
              )}
            </Card>
          )}

          {/* Galerie photos avant / après & Concours photo */}
          {(photos.length > 0 || can_post_after) && (
            <Card className="p-6 sm:p-8">
              <h2 className="flex items-center gap-2 font-serif text-2xl font-medium">
                <Camera className="size-5 text-green" /> Galerie Avant / Après & Concours photo
              </h2>
              {can_post_after && (
                <form onSubmit={submitPhoto} className="mt-4 flex flex-wrap items-center gap-3 rounded-2xl bg-pale/70 p-4">
                  <input ref={photoInput} type="file" accept="image/*" onChange={(ev) => setPhotoFile(ev.target.files[0] || null)} className="text-xs" />
                  <select value={photoType} onChange={(ev) => setPhotoType(ev.target.value)} className="rounded-xl border border-line bg-paper px-3 py-2 text-xs font-semibold">
                    <option value="avant">Avant</option>
                    <option value="apres">Après</option>
                  </select>
                  <label className="flex cursor-pointer items-center gap-1.5 text-xs font-semibold">
                    <input type="checkbox" checked={photoConcours} onChange={(ev) => setPhotoConcours(ev.target.checked)} className="accent-green" />
                    Concours photo
                  </label>
                  <Btn type="submit" size="sm" disabled={busy || !photoFile}>Publier la photo</Btn>
                </form>
              )}
              {photos.length === 0 ? (
                <p className="mt-3 text-sm text-muted">Aucune photo publiée pour le moment.</p>
              ) : (
                <div className="mt-4 grid gap-4 sm:grid-cols-2">
                  {photos.map((ph) => (
                    <div key={ph.id} className="overflow-hidden rounded-2xl border border-line bg-paper">
                      <div className="relative aspect-[16/10]">
                        <img src={ph.url} alt="" className="size-full object-cover" />
                        <div className="absolute top-2.5 left-2.5 flex flex-wrap gap-1.5">
                          <Badge tone="paper">{ph.type_label}</Badge>
                          {ph.is_winner && <Badge tone="lime"><Award className="size-3" /> Gagnante</Badge>}
                        </div>
                      </div>
                      <div className="flex items-center justify-between gap-2 p-3 text-xs">
                        <span className="text-muted">Par <strong className="text-ink">{ph.auteur}</strong></span>
                        <div className="flex items-center gap-2">
                          {ph.est_concours && auth.user && !auth.user.is_staff && (
                            <button
                              type="button"
                              onClick={() => router.post(ph.vote_url, {}, { preserveScroll: true })}
                              disabled={ph.voted}
                              className={cn(
                                "inline-flex cursor-pointer items-center gap-1 rounded-full px-2.5 py-1 font-semibold transition",
                                ph.voted ? "bg-green text-paper" : "bg-mint text-green hover:bg-lime hover:text-deep",
                              )}
                            >
                              <ThumbsUp className="size-3" /> {ph.votes}
                            </button>
                          )}
                          {(!auth.user || auth.user.is_staff || !ph.est_concours) && ph.est_concours && (
                            <span className="inline-flex items-center gap-1 font-semibold text-green">
                              <ThumbsUp className="size-3" /> {ph.votes}
                            </span>
                          )}
                          {ph.can_delete && (
                            <button
                              type="button"
                              aria-label="Supprimer la photo"
                              onClick={() => router.post(ph.delete_url, {}, { preserveScroll: true })}
                              className="cursor-pointer rounded-full p-1 text-[#b4532f] hover:bg-coral/15"
                            >
                              <Trash2 className="size-3.5" />
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          )}

          {/* Mur de remerciements */}
          {(remerciements.length > 0 || can_post_after) && (
            <Card className="p-6 sm:p-8">
              <h2 className="flex items-center gap-2 font-serif text-2xl font-medium">
                <MessageSquareHeart className="size-5 text-green" /> Mur de remerciements
              </h2>
              {can_post_after && (
                <form onSubmit={submitMerci} className="mt-4 flex flex-wrap gap-2">
                  <input
                    type="text"
                    value={merciText}
                    onChange={(ev) => setMerciText(ev.target.value)}
                    placeholder="Laissez un message ou un emoji de remerciement 🌱👏…"
                    maxLength={500}
                    className="min-w-[220px] flex-1 rounded-full border border-line bg-paper px-4 py-2 text-sm outline-none focus:border-green"
                  />
                  <Btn type="submit" size="sm" disabled={busy || !merciText.trim()}>Publier</Btn>
                </form>
              )}
              <div className="mt-4 flex flex-col gap-2.5">
                {remerciements.length === 0 ? (
                  <p className="text-sm text-muted">Aucun message pour le moment.</p>
                ) : (
                  remerciements.map((m) => (
                    <div key={m.id} className="flex items-start justify-between gap-3 rounded-2xl bg-pale/60 px-4 py-3 text-sm">
                      <div>
                        <p className="font-semibold text-ink">{m.auteur} <span className="ml-2 text-xs font-normal text-muted">{fmtDateTime(m.date)}</span></p>
                        <p className="mt-1 text-ink/85">{m.contenu}</p>
                      </div>
                      {m.can_delete && (
                        <button
                          type="button"
                          aria-label="Supprimer le message"
                          onClick={() => router.post(m.delete_url, {}, { preserveScroll: true })}
                          className="cursor-pointer rounded-full p-1 text-[#b4532f] hover:bg-coral/15"
                        >
                          <Trash2 className="size-3.5" />
                        </button>
                      )}
                    </div>
                  ))
                )}
              </div>
            </Card>
          )}

          {e.lat != null && (
            <Card className="overflow-hidden p-2">
              <Suspense fallback={<div className="h-72 animate-pulse rounded-2xl bg-pale" />}>
                <ReportMap reports={[e]} selectedId={e.id} iconFor={() => Icon} colorFor={() => EVENT_COLORS[e.status]} label="Lieu de l'événement" className="h-72 rounded-2xl" />
              </Suspense>
            </Card>
          )}
        </div>

        {/* Colonne droite */}
        <div className="flex flex-col gap-5">
          <Card className="p-6">
            <h2 className="mb-4 font-serif text-xl font-medium">Informations pratiques</h2>
            <dl className="flex flex-col gap-4 text-sm">
              <div className="flex gap-3">
                <CalendarClock className="mt-0.5 size-4 shrink-0 text-green" />
                <div>
                  <dt className="text-xs text-muted">Date et heure</dt>
                  <dd className="font-medium capitalize">{fmtDateTime(e.date)}</dd>
                  {e.date_end && <dd className="text-xs text-muted">Fin prévue : {fmtDateTime(e.date_end)}</dd>}
                </div>
              </div>
              <div className="flex gap-3">
                <MapPin className="mt-0.5 size-4 shrink-0 text-green" />
                <div>
                  <dt className="text-xs text-muted">Lieu</dt>
                  <dd className="font-medium">{e.place}</dd>
                  {e.address && <dd className="text-xs text-muted">{e.address}</dd>}
                </div>
              </div>
              <div className="flex gap-3">
                <Users className="mt-0.5 size-4 shrink-0 text-green" />
                <div>
                  <dt className="text-xs text-muted">Capacité & participants</dt>
                  <dd className="font-medium">
                    {e.participants} inscrit{e.participants > 1 ? "s" : ""}
                    {e.capacite ? ` / ${e.capacite} places` : ""}
                  </dd>
                  {e.places_restantes !== null && (
                    <dd className={cn("text-xs font-semibold", e.est_complet ? "text-[#b4532f]" : "text-green")}>
                      {e.est_complet ? "Complet" : `Il reste ${e.places_restantes} place${e.places_restantes > 1 ? "s" : ""} disponible${e.places_restantes > 1 ? "s" : ""}`}
                    </dd>
                  )}
                  {e.waitlist_count > 0 && (
                    <dd className="text-xs text-muted">{e.waitlist_count} personne(s) en liste d'attente</dd>
                  )}
                </div>
              </div>
            </dl>

            {/* Calendrier & Partage */}
            {e.statut_moderation === "published" && (
              <div className="mt-5 flex flex-col gap-2 border-t border-line pt-4">
                <Btn href={e.ics_url} external variant="soft" size="sm" icon={CalendarPlus} className="w-full">
                  Ajouter à mon calendrier (.ics)
                </Btn>
                <div className="grid grid-cols-2 gap-2">
                  <Btn href={whatsappHref} external target="_blank" rel="noopener noreferrer" variant="ghost" size="sm" icon={Share2}>
                    WhatsApp
                  </Btn>
                  <Btn onClick={copyLink} variant="ghost" size="sm" icon={copied ? Check : Copy}>
                    {copied ? "Lien copié !" : "Copier le lien"}
                  </Btn>
                </div>
              </div>
            )}

            {/* Report météo pour organisateur / admin */}
            {can_report_meteo && (
              <div className="mt-4 border-t border-line pt-4">
                {!showReportForm ? (
                  <Btn variant="ghost" size="sm" icon={CloudRain} onClick={() => setShowReportForm(true)} className="w-full">
                    Déclarer un report météo
                  </Btn>
                ) : (
                  <form onSubmit={submitReportMeteo} className="flex flex-col gap-2">
                    <label className="text-xs font-semibold">
                      Nouvelle date de repli
                      <input
                        type="datetime-local"
                        value={dateRepli}
                        onChange={(ev) => setDateRepli(ev.target.value)}
                        required
                        className="mt-1 w-full rounded-xl border border-line bg-paper px-3 py-2 text-xs"
                      />
                    </label>
                    <div className="flex gap-2">
                      <Btn type="submit" size="sm" disabled={busy || !dateRepli} className="flex-1">Confirmer le report</Btn>
                      <Btn variant="ghost" size="sm" onClick={() => setShowReportForm(false)}>Annuler</Btn>
                    </div>
                  </form>
                )}
              </div>
            )}
          </Card>

          <Card className="p-6">
            <h2 className="mb-3 font-serif text-xl font-medium">Participants ({e.participants})</h2>
            {participants_list.length === 0 ? (
              <p className="text-sm text-muted">Soyez le premier à participer !</p>
            ) : (
              <ul className="flex flex-wrap gap-1.5">
                {participants_list.map((name, i) => (
                  <li key={`${name}-${i}`} className="rounded-full bg-mint px-3 py-1 text-xs font-semibold text-green">{name}</li>
                ))}
                {e.participants > participants_list.length && <li className="px-2 py-1 text-xs text-muted">+{e.participants - participants_list.length} autres</li>}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}

EvenementDetail.layout = appLayout;
