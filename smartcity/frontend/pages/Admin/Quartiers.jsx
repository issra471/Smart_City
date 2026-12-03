// Quartiers de la ville (zones sur la carte) et messages aux habitants.
import { useState } from "react";
import { Head, router } from "@inertiajs/react";
import { LoaderCircle, MapPinned, Megaphone, Pencil, Plus, Send, Trash2, Users, X } from "lucide-react";
import QuartierMap from "../../components/QuartierMap";
import { adminLayout } from "../../layouts/AppShell";
import { Btn, Card, PageHeader, cn, fmtRelative } from "../../lib/ui";

const INPUT = "w-full rounded-2xl border border-line bg-paper px-4 py-3 text-[15px] outline-none transition focus:border-green focus:ring-4 focus:ring-green/10";

function Editor({ draft, setDraft, onClose, url }) {
  const [busy, setBusy] = useState(false);
  const save = () =>
    router.post(url, { nom: draft.name, lat: draft.lat ?? "", lng: draft.lng ?? "", rayon: draft.radius }, { forceFormData: true, preserveScroll: true, onStart: () => setBusy(true), onFinish: () => setBusy(false), onSuccess: onClose });

  return (
    <Card className="border-coral/40 p-6">
      <div className="flex items-center justify-between">
        <h2 className="font-serif text-2xl">{draft.id ? `Modifier ${draft.original}` : "Nouveau quartier"}</h2>
        <button type="button" aria-label="Fermer" onClick={onClose} className="grid size-8 cursor-pointer place-items-center rounded-full hover:bg-pale">
          <X className="size-4" />
        </button>
      </div>
      <label className="mt-4 block text-sm font-semibold">
        Nom
        <input id="quartier-nom" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} maxLength={80} placeholder="Ex. Ariana" className={cn(INPUT, "mt-2")} />
      </label>
      <p className={cn("mt-4 rounded-2xl px-4 py-3 text-sm", draft.lat == null ? "animate-pulse bg-coral/10 text-[#b4532f]" : "bg-pale text-muted")}>
        {draft.lat == null ? "Cliquez sur la carte pour placer le centre du quartier." : "Centre placé. Cliquez ailleurs sur la carte pour le déplacer."}
      </p>
      <label className="mt-4 block text-sm font-semibold">
        Rayon : {(draft.radius / 1000).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} km
        <input id="quartier-rayon" type="range" min={300} max={6000} step={100} value={draft.radius} onChange={(e) => setDraft({ ...draft, radius: Number(e.target.value) })} className="mt-3 w-full accent-[#087a5b]" />
      </label>
      <Btn className="mt-5 w-full" disabled={busy || draft.name.trim().length < 2 || draft.lat == null} onClick={save}>
        {busy && <LoaderCircle className="size-4 animate-spin" />} Enregistrer
      </Btn>
    </Card>
  );
}

function Row({ q, onEdit }) {
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  return (
    <li className="flex flex-wrap items-center gap-3 px-5 py-3.5">
      <div className="min-w-0 flex-1">
        <p className="font-semibold">{q.name}</p>
        <p className="mt-0.5 flex flex-wrap gap-x-3 text-xs text-muted">
          <span className="flex items-center gap-1">
            <Users className="size-3.5" /> {q.followers} habitant{q.followers > 1 ? "s" : ""}
          </span>
          <span>{q.open} signalement{q.open > 1 ? "s" : ""} ouvert{q.open > 1 ? "s" : ""}</span>
          <span>rayon {(q.radius / 1000).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} km</span>
        </p>
      </div>
      {confirm ? (
        <span className="flex items-center gap-1.5">
          <Btn size="sm" variant="ghost" onClick={() => setConfirm(false)} disabled={busy}>
            Non
          </Btn>
          <Btn size="sm" variant="danger" disabled={busy} onClick={() => router.post(q.delete_url, {}, { preserveScroll: true, onStart: () => setBusy(true), onFinish: () => setBusy(false) })}>
            Supprimer
          </Btn>
        </span>
      ) : (
        <span className="flex items-center gap-1">
          <button type="button" onClick={onEdit} aria-label={`Modifier ${q.name}`} className="grid size-9 cursor-pointer place-items-center rounded-full text-muted hover:bg-mint hover:text-green">
            <Pencil className="size-4" />
          </button>
          <button type="button" onClick={() => setConfirm(true)} aria-label={`Supprimer ${q.name}`} className="grid size-9 cursor-pointer place-items-center rounded-full text-muted hover:bg-coral/10 hover:text-[#b4532f]">
            <Trash2 className="size-4" />
          </button>
        </span>
      )}
    </li>
  );
}

function Announce({ quartiers, url }) {
  const [quartier, setQuartier] = useState("");
  const [titre, setTitre] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const target = quartier ? quartiers.find((q) => String(q.id) === quartier) : null;
  const reach = target ? target.followers : null;

  const send = () =>
    router.post(url, { quartier, titre, message }, { forceFormData: true, preserveScroll: true, onStart: () => setBusy(true), onFinish: () => setBusy(false), onSuccess: () => (setTitre(""), setMessage("")) });

  return (
    <Card id="message" className="scroll-mt-6 p-6">
      <h2 className="flex items-center gap-2 font-serif text-2xl">
        <Megaphone className="size-5 text-green" /> Envoyer un message
      </h2>
      <p className="mt-1 mb-4 text-sm text-muted">Il arrive dans la cloche 🔔 des habitants qui suivent le quartier.</p>
      <div className="flex flex-col gap-3">
        <select id="annonce-quartier" value={quartier} onChange={(e) => setQuartier(e.target.value)} className={INPUT} aria-label="Destinataires">
          <option value="">Toute la ville (tous les citoyens)</option>
          {quartiers.map((q) => (
            <option key={q.id} value={q.id}>
              {q.name} · {q.followers} habitant{q.followers > 1 ? "s" : ""}
            </option>
          ))}
        </select>
        <input id="annonce-titre" value={titre} onChange={(e) => setTitre(e.target.value)} maxLength={120} placeholder="Ex. Coupure d'eau demain de 9 h à 13 h" className={INPUT} />
        <textarea id="annonce-message" value={message} onChange={(e) => setMessage(e.target.value)} maxLength={300} rows={2} placeholder="Détails (facultatif) : rues concernées, conseils…" className={cn(INPUT, "resize-none")} />
        <Btn icon={Send} disabled={busy || titre.trim().length < 3} onClick={send}>
          {busy && <LoaderCircle className="size-4 animate-spin" />}
          Envoyer{reach != null ? ` à ${reach} habitant${reach > 1 ? "s" : ""}` : " à tous"}
        </Btn>
      </div>
    </Card>
  );
}

export default function AdminQuartiers({ quartiers, annonces, citizens, actions }) {
  const [draft, setDraft] = useState(null);
  const edit = (q) => setDraft({ id: q.id, original: q.name, name: q.name, lat: q.lat, lng: q.lng, radius: q.radius, url: q.edit_url });
  const create = () => setDraft({ id: null, name: "", lat: null, lng: null, radius: 1500, url: actions.create });
  const followed = quartiers.reduce((n, q) => n + q.followers, 0);

  return (
    <>
      <Head title="Quartiers" />
      <PageHeader eyebrow="Administration" title="Quartiers" subtitle={`${quartiers.length} quartiers · ${citizens} citoyens inscrits · ${followed} abonnements`} icon={MapPinned}>
        {!draft && (
          <Btn icon={Plus} onClick={create}>
            Nouveau quartier
          </Btn>
        )}
      </PageHeader>

      <div className="grid items-start gap-5 lg:grid-cols-[1.4fr_1fr]">
        <Card className="overflow-hidden p-2">
          <QuartierMap quartiers={quartiers} draft={draft} onMapClick={draft ? (lat, lng) => setDraft((d) => ({ ...d, lat, lng })) : undefined} className="h-[26rem] rounded-[1.4rem] lg:h-[34rem]" />
        </Card>
        <div className="flex flex-col gap-5">
          {draft && <Editor draft={draft} setDraft={setDraft} onClose={() => setDraft(null)} url={draft.url} />}
          <Card className="overflow-hidden">
            <ul className="divide-y divide-line/70">
              {quartiers.map((q) => (
                <Row key={q.id} q={q} onEdit={() => edit(q)} />
              ))}
            </ul>
          </Card>
        </div>
      </div>

      <div className="mt-5 grid items-start gap-5 lg:grid-cols-2">
        <Announce quartiers={quartiers} url={actions.announce} />
        <Card className="p-6">
          <h2 className="font-serif text-2xl">Messages envoyés</h2>
          {annonces.length === 0 ? (
            <p className="mt-3 text-sm text-muted">Aucun message pour l'instant.</p>
          ) : (
            <ul className="mt-4 flex flex-col gap-2">
              {annonces.map((a) => (
                <li key={a.id} className="rounded-2xl bg-pale p-3">
                  <p className="text-sm font-semibold">{a.title}</p>
                  {a.message && <p className="mt-0.5 text-xs text-muted">{a.message}</p>}
                  <p className="mt-1 text-[11px] text-muted">
                    {a.district} · {a.recipients} destinataire{a.recipients > 1 ? "s" : ""} · {fmtRelative(a.date)} · {a.author}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}

AdminQuartiers.layout = adminLayout;
