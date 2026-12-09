import { useMemo, useState } from "react";
import { Head, Link, router } from "@inertiajs/react";
import {
  ArrowUpRight,
  Award,
  CalendarHeart,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  CloudRain,
  Eye,
  EyeOff,
  Leaf,
  LoaderCircle,
  MapPin,
  Search,
  ThumbsUp,
  Trash2,
  Users,
  XCircle,
} from "lucide-react";
import { adminLayout } from "../../layouts/AppShell";
import { Badge, Btn, Chips, EmptyState, EVENT_COLORS, EVENT_ICONS, PageHeader, STATUS_TONE, cn, fmtDateTime, fmtRelative } from "../../lib/ui";

const MOD_TONE = {
  published: "green",
  pending: "amber",
  rejected: "coral",
};

function Row({ e }) {
  const Icon = EVENT_ICONS[e.category] || CalendarHeart;
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [showReject, setShowReject] = useState(false);
  const [motifRefus, setMotifRefus] = useState("");
  const [expanded, setExpanded] = useState(false);

  // Impact & report
  const [dechetsKg, setDechetsKg] = useState(String(e.dechets_kg || 0));
  const [arbresPlantes, setArbresPlantes] = useState(String(e.arbres_plantes || 0));
  const [personnesSens, setPersonnesSens] = useState(String(e.personnes_sensibilisees || 0));
  const [impactDesc, setImpactDesc] = useState(e.impact_description || "");
  const [dateRepli, setDateRepli] = useState("");

  const post = (url, data = {}, onDone) => {
    router.post(url, data, {
      forceFormData: true,
      preserveScroll: true,
      onStart: () => setBusy(true),
      onFinish: () => {
        setBusy(false);
        onDone?.();
      },
    });
  };

  const remove = () => post(`/evenements/${e.id}/supprimer/`);

  return (
    <article className={cn("relative overflow-hidden rounded-[1.5rem] border border-line bg-paper p-4 pl-5 transition hover:shadow-[0_14px_36px_#15362e14]", e.status === "passe" && "opacity-85")}>
      <i aria-hidden="true" className="absolute inset-y-0 left-0 w-1.5" style={{ background: EVENT_COLORS[e.status] }} />
      <div className="flex items-start gap-3">
        {e.image ? (
          <img src={e.image} alt="" className="size-12 shrink-0 rounded-xl object-cover" />
        ) : (
          <span className="grid size-12 shrink-0 place-items-center rounded-xl text-paper" style={{ background: EVENT_COLORS[e.status] }}>
            <Icon className="size-5" />
          </span>
        )}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge tone={MOD_TONE[e.statut_moderation] || "muted"} dot>{e.statut_moderation_label}</Badge>
            <Badge tone={STATUS_TONE[e.status]}>{e.status_label}</Badge>
            <Badge tone="muted">{e.category_label}</Badge>
            {e.est_reporte && <Badge tone="amber"><CloudRain className="size-3" /> Reporté</Badge>}
          </div>
          <Link href={e.url} className="mt-1 block truncate font-serif text-xl leading-tight font-medium hover:underline">
            {e.title}
          </Link>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-muted">
            <span className="flex items-center gap-1"><MapPin className="size-3" /> {e.place}</span>
            <span>·</span>
            <span>{fmtDateTime(e.date)}</span>
            <span>·</span>
            <span className="flex items-center gap-1">
              <Users className="size-3" /> {e.participants}{e.capacite ? `/${e.capacite}` : ""}
            </span>
            {e.waitlist_count > 0 && <span>· {e.waitlist_count} en attente</span>}
          </p>
          {e.statut_moderation === "rejected" && e.motif_refus && (
            <p className="mt-1 text-xs text-[#b4532f]">Motif : {e.motif_refus}</p>
          )}
        </div>
      </div>

      {/* Actions principales */}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-line/70 pt-3">
        <span className="text-xs text-muted">Par <strong className="text-ink">{e.author}</strong> · {fmtRelative(e.created)}</span>
        <div className="flex flex-wrap items-center gap-1.5">
          {e.statut_moderation === "pending" && (
            <>
              <Btn size="sm" variant="primary" icon={CheckCircle2} onClick={() => post(e.approve_url)} disabled={busy}>
                Approuver
              </Btn>
              <Btn size="sm" variant="danger" icon={XCircle} onClick={() => setShowReject((v) => !v)} disabled={busy}>
                Refuser
              </Btn>
            </>
          )}
          {e.statut_moderation === "rejected" && (
            <Btn size="sm" variant="soft" icon={CheckCircle2} onClick={() => post(e.approve_url)} disabled={busy}>
              Publier
            </Btn>
          )}
          <Btn size="sm" variant="ghost" icon={expanded ? ChevronUp : ChevronDown} onClick={() => setExpanded((v) => !v)}>
            Gérer
          </Btn>
          <Link href={e.url} className="inline-flex items-center gap-1 rounded-full px-3 py-1.5 text-xs font-semibold text-green hover:bg-mint">
            Détail <ArrowUpRight className="size-3.5" />
          </Link>
          {!confirm ? (
            <button type="button" onClick={() => setConfirm(true)} className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-coral/40 px-3 py-1.5 text-xs font-semibold text-[#b4532f] hover:bg-coral/10">
              <Trash2 className="size-3.5" /> Supprimer
            </button>
          ) : (
            <span className="flex items-center gap-1.5">
              <button type="button" onClick={remove} disabled={busy} className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-[#b4532f] px-3 py-1.5 text-xs font-semibold text-paper disabled:opacity-50">
                {busy && <LoaderCircle className="size-3 animate-spin" />} Oui
              </button>
              <button type="button" onClick={() => setConfirm(false)} className="cursor-pointer rounded-full border border-line px-2.5 py-1.5 text-xs">Non</button>
            </span>
          )}
        </div>
      </div>

      {/* Formulaire de refus */}
      {showReject && (
        <form
          onSubmit={(ev) => {
            ev.preventDefault();
            if (motifRefus.trim().length < 3) return;
            post(e.reject_url, { motif_refus: motifRefus.trim() }, () => {
              setShowReject(false);
              setMotifRefus("");
            });
          }}
          className="mt-3 flex flex-wrap items-center gap-2 border-t border-line pt-3"
        >
          <input
            type="text"
            value={motifRefus}
            onChange={(ev) => setMotifRefus(ev.target.value)}
            placeholder="Motif obligatoire du refus (3 caractères min)…"
            className="min-w-[220px] flex-1 rounded-full border border-line bg-paper px-3.5 py-1.5 text-xs outline-none focus:border-green"
          />
          <Btn type="submit" size="sm" variant="danger" disabled={busy || motifRefus.trim().length < 3}>
            Confirmer le refus
          </Btn>
          <Btn size="sm" variant="ghost" onClick={() => setShowReject(false)}>Annuler</Btn>
        </form>
      )}

      {/* Panneau avancé : participants, attente, impact, report, photos, remerciements */}
      {expanded && (
        <div className="mt-4 flex flex-col gap-4 border-t border-line pt-4 text-xs">
          {/* Participants & Liste d'attente */}
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="rounded-2xl bg-pale/60 p-3">
              <p className="mb-2 font-semibold text-ink">Participants ({e.participants_detail?.length || 0})</p>
              {e.participants_detail?.length ? (
                <ul className="flex flex-wrap gap-1.5">
                  {e.participants_detail.map((u) => (
                    <li key={u.id} className="inline-flex items-center gap-1 rounded-full bg-paper px-2.5 py-1 border border-line">
                      <span>{u.name}</span>
                      <button type="button" onClick={() => post(u.remove_url)} className="cursor-pointer text-[#b4532f] hover:underline" title="Retirer">×</button>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-muted">Aucun inscrit.</p>
              )}
            </div>
            <div className="rounded-2xl bg-pale/60 p-3">
              <p className="mb-2 font-semibold text-ink">Liste d'attente ({e.waitlist_detail?.length || 0})</p>
              {e.waitlist_detail?.length ? (
                <ul className="flex flex-col gap-1">
                  {e.waitlist_detail.map((w, idx) => (
                    <li key={w.id} className="flex items-center justify-between rounded-xl bg-paper px-2.5 py-1 border border-line">
                      <span>#{idx + 1} · {w.name}</span>
                      <button type="button" onClick={() => post(w.remove_url)} className="cursor-pointer text-[#b4532f] hover:underline">Retirer</button>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-muted">Liste d'attente vide.</p>
              )}
            </div>
          </div>

          {/* Impact & Report météo */}
          <div className="grid gap-4 sm:grid-cols-2">
            <form
              onSubmit={(ev) => {
                ev.preventDefault();
                post(e.impact_url, {
                  dechets_kg: dechetsKg,
                  arbres_plantes: arbresPlantes,
                  personnes_sensibilisees: personnesSens,
                  impact_description: impactDesc,
                  next: "/evenements/gestion/",
                });
              }}
              className="rounded-2xl bg-pale/60 p-3"
            >
              <p className="mb-2 flex items-center gap-1.5 font-semibold text-green"><Leaf className="size-3.5" /> Impact</p>
              <div className="grid grid-cols-3 gap-2">
                <input type="number" step="0.1" min="0" value={dechetsKg} onChange={(ev) => setDechetsKg(ev.target.value)} placeholder="Kg" className="rounded-xl border border-line bg-paper px-2 py-1" />
                <input type="number" min="0" value={arbresPlantes} onChange={(ev) => setArbresPlantes(ev.target.value)} placeholder="Arbres" className="rounded-xl border border-line bg-paper px-2 py-1" />
                <input type="number" min="0" value={personnesSens} onChange={(ev) => setPersonnesSens(ev.target.value)} placeholder="Pers." className="rounded-xl border border-line bg-paper px-2 py-1" />
              </div>
              <input type="text" value={impactDesc} onChange={(ev) => setImpactDesc(ev.target.value)} placeholder="Description de l'impact…" className="mt-2 w-full rounded-xl border border-line bg-paper px-2.5 py-1" />
              <div className="mt-2 flex justify-end">
                <Btn type="submit" size="sm" disabled={busy}>Enregistrer impact</Btn>
              </div>
            </form>

            <form
              onSubmit={(ev) => {
                ev.preventDefault();
                if (!dateRepli) return;
                post(e.report_meteo_url, { date_repli: dateRepli, next: "/evenements/gestion/" }, () => setDateRepli(""));
              }}
              className="rounded-2xl bg-pale/60 p-3"
            >
              <p className="mb-2 flex items-center gap-1.5 font-semibold text-[#7a5a10]"><CloudRain className="size-3.5" /> Déclarer un report météo</p>
              <input type="datetime-local" value={dateRepli} onChange={(ev) => setDateRepli(ev.target.value)} className="w-full rounded-xl border border-line bg-paper px-2.5 py-1.5" />
              <div className="mt-2 flex justify-end">
                <Btn type="submit" size="sm" variant="ghost" disabled={busy || !dateRepli}>Reporter & notifier</Btn>
              </div>
            </form>
          </div>

          {/* Modération photos & concours */}
          {e.photos_admin?.length > 0 && (
            <div className="rounded-2xl bg-pale/60 p-3">
              <p className="mb-2 font-semibold text-ink">Photos & Résultats concours ({e.photos_admin.length})</p>
              <div className="grid gap-2 sm:grid-cols-3">
                {e.photos_admin.map((ph) => (
                  <div key={ph.id} className="overflow-hidden rounded-xl border border-line bg-paper p-2">
                    <img src={ph.url} alt="" className={cn("h-24 w-full rounded-lg object-cover", ph.masquee && "opacity-40")} />
                    <div className="mt-1.5 flex items-center justify-between gap-1">
                      <span className="truncate">{ph.auteur} ({ph.type_label})</span>
                      {ph.est_concours && (
                        <span className="inline-flex items-center gap-0.5 font-semibold text-green">
                          {ph.is_winner && <Award className="size-3 text-amber-500" />}
                          <ThumbsUp className="size-3" /> {ph.votes}
                        </span>
                      )}
                    </div>
                    <div className="mt-1.5 flex justify-end gap-1.5">
                      <button type="button" onClick={() => post(ph.moderate_url)} className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-ink/5 px-2 py-0.5 hover:bg-ink/10">
                        {ph.masquee ? <><Eye className="size-3" /> Rétablir</> : <><EyeOff className="size-3" /> Masquer</>}
                      </button>
                      <button type="button" onClick={() => post(ph.delete_url, { next: "/evenements/gestion/" })} className="cursor-pointer rounded-full bg-coral/15 px-2 py-0.5 text-[#b4532f]">
                        Supprimer
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Modération mur de remerciements */}
          {e.remerciements_admin?.length > 0 && (
            <div className="rounded-2xl bg-pale/60 p-3">
              <p className="mb-2 font-semibold text-ink">Mur de remerciements ({e.remerciements_admin.length})</p>
              <div className="flex flex-col gap-1.5">
                {e.remerciements_admin.map((m) => (
                  <div key={m.id} className="flex items-center justify-between gap-2 rounded-xl border border-line bg-paper px-3 py-1.5">
                    <span className="truncate"><strong>{m.auteur} :</strong> {m.contenu}</span>
                    <button type="button" onClick={() => post(m.delete_url, { next: "/evenements/gestion/" })} className="shrink-0 cursor-pointer text-[#b4532f] hover:underline">
                      Supprimer
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </article>
  );
}

export default function AdminEvenements({ items, categories, moderation_counts }) {
  const [modStatus, setModStatus] = useState("");
  const [status, setStatus] = useState("");
  const [category, setCategory] = useState("");
  const [query, setQuery] = useState("");

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter(
      (e) =>
        (!modStatus || e.statut_moderation === modStatus) &&
        (!status || e.status === status) &&
        (!category || e.category === category) &&
        (!q || e.title.toLowerCase().includes(q) || (e.place || "").toLowerCase().includes(q) || (e.author || "").toLowerCase().includes(q)),
    );
  }, [items, modStatus, status, category, query]);

  const modChips = [
    { value: "", label: "Tous", count: items.length },
    { value: "pending", label: "En attente", count: moderation_counts?.pending || 0 },
    { value: "published", label: "Publiés", count: moderation_counts?.published || 0 },
    { value: "rejected", label: "Refusés", count: moderation_counts?.rejected || 0 },
  ];
  const statusChips = [
    { value: "", label: "Toutes dates", count: items.length },
    { value: "avenir", label: "À venir", count: items.filter((e) => e.status === "avenir").length },
    { value: "en_cours", label: "En cours", count: items.filter((e) => e.status === "en_cours").length },
    { value: "passe", label: "Passés", count: items.filter((e) => e.status === "passe").length },
  ];
  const catChips = [{ value: "", label: "Toutes" }, ...categories.map((c) => ({ ...c, icon: EVENT_ICONS[c.value] }))];

  return (
    <>
      <Head title="Gestion des événements" />
      <PageHeader
        eyebrow="Administration"
        title="Événements"
        subtitle="Validez les propositions citoyennes, gérez les participants, les impacts, les reports météo et le concours photo."
        icon={CalendarHeart}
      >
        <Btn href="/evenements/nouveau/" size="md">Créer un événement</Btn>
      </PageHeader>

      {/* Compteurs de modération */}
      <div className="grain relative mb-6 grid grid-cols-3 gap-px overflow-hidden rounded-[1.75rem] bg-deep text-paper">
        <button type="button" onClick={() => setModStatus(modStatus === "pending" ? "" : "pending")} className={cn("cursor-pointer px-5 py-4 text-left transition hover:bg-white/5", modStatus === "pending" && "bg-white/10")}>
          <p className="font-serif text-4xl leading-none font-medium text-[#f4c95d]">{moderation_counts?.pending || 0}</p>
          <p className="mt-1.5 text-sm text-paper/60">en attente</p>
        </button>
        <button type="button" onClick={() => setModStatus(modStatus === "published" ? "" : "published")} className={cn("cursor-pointer px-5 py-4 text-left transition hover:bg-white/5", modStatus === "published" && "bg-white/10")}>
          <p className="font-serif text-4xl leading-none font-medium text-lime">{moderation_counts?.published || 0}</p>
          <p className="mt-1.5 text-sm text-paper/60">publiés</p>
        </button>
        <button type="button" onClick={() => setModStatus(modStatus === "rejected" ? "" : "rejected")} className={cn("cursor-pointer px-5 py-4 text-left transition hover:bg-white/5", modStatus === "rejected" && "bg-white/10")}>
          <p className="font-serif text-4xl leading-none font-medium text-[#f0906a]">{moderation_counts?.rejected || 0}</p>
          <p className="mt-1.5 text-sm text-paper/60">refusés</p>
        </button>
      </div>

      {items.length === 0 ? (
        <EmptyState icon={CalendarHeart} title="Aucun événement" text="Aucun événement proposé pour le moment." />
      ) : (
        <>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <Chips options={modChips} value={modStatus} onChange={setModStatus} />
            <label className="relative w-full sm:w-64">
              <Search className="pointer-events-none absolute top-1/2 left-4 size-4 -translate-y-1/2 text-muted" />
              <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Titre, lieu ou auteur…" aria-label="Rechercher" className="w-full rounded-full border border-line bg-paper py-2.5 pr-4 pl-11 text-sm outline-none transition focus:border-green focus:ring-4 focus:ring-green/10" />
            </label>
          </div>
          <div className="mb-3">
            <Chips options={statusChips} value={status} onChange={setStatus} />
          </div>
          <div className="mb-6">
            <Chips options={catChips} value={category} onChange={setCategory} />
          </div>

          {shown.length === 0 ? (
            <EmptyState icon={Search} title="Aucun résultat" text="Essayez un autre filtre.">
              <Btn variant="ghost" onClick={() => (setModStatus(""), setStatus(""), setCategory(""), setQuery(""))}>Tout afficher</Btn>
            </EmptyState>
          ) : (
            <div className="grid gap-3">
              {shown.map((e) => <Row key={e.id} e={e} />)}
            </div>
          )}
        </>
      )}
    </>
  );
}

AdminEvenements.layout = adminLayout;
