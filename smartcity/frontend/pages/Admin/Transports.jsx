// Propositions de transports envoyées par les citoyens (sprint 3 : tri par l'IA).
// L'IA a vérifié la photo à l'envoi (type, nombre, état) ; la ville y ajoute le besoin de la station et la fiabilité
// du citoyen, et donne son avis avec un motif de refus déjà rédigé. L'administrateur décide toujours.
// Le calcul est dans mobilite/ia/propositions.py.
import { useState } from "react";
import { Head, Link, router } from "@inertiajs/react";
import { ArrowLeft, Bike, Camera, Check, CircleAlert, CircleCheck, CircleX, Inbox, LoaderCircle, MapPin, ScanSearch, ShieldAlert, ShieldCheck, ShieldQuestion, Sparkles } from "lucide-react";
import CancelWithReason from "../../components/CancelWithReason";
import { adminLayout } from "../../layouts/AppShell";
import { Badge, Btn, Card, Chips, EmptyState, PageHeader, STATION_ICONS, STATUS_TONE, cn, fmtRelative, fmtShort } from "../../lib/ui";

const VERDICT = {
  accepter: { label: "Avis : accepter", short: "À accepter", icon: ShieldCheck, cls: "bg-mint text-green", ring: "border-green/25" },
  verifier: { label: "Avis : à vérifier", short: "À vérifier", icon: ShieldQuestion, cls: "bg-[#f4c95d]/30 text-[#7a5a10]", ring: "border-[#d99a16]/35" },
  refuser: { label: "Avis : refus conseillé", short: "Refus conseillé", icon: ShieldAlert, cls: "bg-coral/15 text-[#b4532f]", ring: "border-coral/35" },
};
const TON = {
  ok: { icon: CircleCheck, cls: "text-green" },
  attention: { icon: CircleAlert, cls: "text-[#b07d12]" },
  bloquant: { icon: CircleX, cls: "text-[#c4552f]" },
};

function Photo({ src, label }) {
  if (!src)
    return (
      <div className="grid h-full min-h-44 place-items-center rounded-[1.3rem] border border-dashed border-line bg-pale/60 p-4 text-center text-xs text-muted">
        <span>
          <Camera className="mx-auto mb-2 size-6 opacity-50" />
          Pas de photo
        </span>
      </div>
    );
  return (
    <a href={src} target="_blank" rel="noreferrer" className="group relative block h-full min-h-44 overflow-hidden rounded-[1.3rem] bg-pale" title="Voir la photo en grand">
      <img src={src} alt={label} className="absolute inset-0 size-full object-cover transition duration-500 group-hover:scale-105" />
      <span className="absolute right-2 bottom-2 rounded-full bg-deep/75 px-2.5 py-1 text-[11px] font-semibold text-paper opacity-0 backdrop-blur transition group-hover:opacity-100">Agrandir</span>
    </a>
  );
}

/** Une proposition en attente : photo, avis de la ville, raisons, décision. */
function ProposalCard({ r }) {
  const [busy, setBusy] = useState(null);
  const v = VERDICT[r.avis.verdict];
  const Icon = STATION_ICONS[r.type] || Bike;
  const post = (url, data, what) => router.post(url, data, { forceFormData: true, preserveScroll: true, onStart: () => setBusy(what), onFinish: () => setBusy(null) });
  const ailleurs = r.avis.besoin.ailleurs;

  return (
    <li className={cn("grid gap-4 rounded-[1.75rem] border bg-paper p-3 sm:grid-cols-[13rem_1fr] sm:p-4", v.ring)}>
      <Photo src={r.photo} label={`Photo de ${r.units} × ${r.type_label}`} />
      <div className="flex min-w-0 flex-col p-1 sm:p-0">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className={cn("inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[13px] font-bold", v.cls)}>
            <v.icon className="size-4" /> {v.label}
          </span>
          <span className="text-xs text-muted">{fmtRelative(r.date)}</span>
        </div>
        <h3 className="mt-3 flex items-center gap-2 text-lg font-semibold">
          <Icon className="size-5 text-green" /> {r.units} × {r.type_label}
        </h3>
        <p className="flex flex-wrap items-center gap-x-1.5 text-sm text-muted">
          <MapPin className="size-3.5" /> {r.station} · proposé par <b className="font-semibold text-ink">{r.author}</b>
        </p>

        {r.ai?.description && (
          <p className="mt-3 flex gap-2 rounded-xl bg-ink/[0.035] px-3 py-2 text-[13px] leading-snug text-ink/80">
            <Sparkles className="mt-0.5 size-3.5 shrink-0 text-green" />
            <span>
              {r.ai.description} <span className="whitespace-nowrap text-muted">· confiance {Math.round(r.ai.confiance * 100)} %</span>
            </span>
          </p>
        )}

        <ul className="mt-3 space-y-1.5">
          {r.avis.raisons.map((x, i) => {
            const t = TON[x.ton];
            return (
              <li key={i} className="flex gap-2 text-[13px] leading-snug">
                <t.icon className={cn("mt-px size-4 shrink-0", t.cls)} /> <span>{x.texte}</span>
              </li>
            );
          })}
        </ul>
        {ailleurs && (
          <p className="mt-2 flex gap-2 rounded-xl bg-mint/60 px-3 py-2 text-[13px] text-green">
            <MapPin className="mt-px size-4 shrink-0" /> {ailleurs.texte}
          </p>
        )}

        <div className="mt-auto flex flex-wrap items-center gap-2 pt-4">
          <Btn size="sm" variant={r.avis.verdict === "refuser" ? "ghost" : "primary"} icon={busy === "ok" ? LoaderCircle : Check} disabled={busy != null} onClick={() => post(r.decide_url, { decision: "approuve" }, "ok")}>
            Approuver
          </Btn>
          <CancelWithReason url={r.decide_url} extra={{ decision: "refuse" }} label="Refuser" confirmLabel="Envoyer le refus" placeholder="Motif du refus (visible par le citoyen)" initial={r.avis.motif} />
          {r.analyse_url && !r.ai && (
            <Btn size="sm" variant="soft" icon={busy === "ia" ? LoaderCircle : ScanSearch} disabled={busy != null} onClick={() => post(r.analyse_url, {}, "ia")}>
              Analyser la photo avec l'IA
            </Btn>
          )}
        </div>
      </div>
    </li>
  );
}

export default function AdminTransports({ rows, station_create_url, back_url }) {
  const [filter, setFilter] = useState("tous");
  const pending = rows.filter((r) => r.status === "en_attente");
  const done = rows.filter((r) => r.status !== "en_attente");
  const count = (v) => pending.filter((r) => r.avis.verdict === v).length;
  const shown = filter === "tous" ? pending : pending.filter((r) => r.avis.verdict === filter);
  const options = [
    { value: "tous", label: "Toutes", count: pending.length },
    ...Object.entries(VERDICT).map(([value, v]) => ({ value, label: v.short, icon: v.icon, count: count(value) })),
  ];

  return (
    <>
      <Head title="Propositions de transport" />
      <Link href={back_url} className="mb-5 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-muted hover:bg-mint hover:text-ink">
        <ArrowLeft className="size-4" /> Gestion mobilité
      </Link>
      <PageHeader
        eyebrow="Gestion · IA"
        title="Propositions de transport"
        subtitle={
          pending.length
            ? `${pending.length} proposition${pending.length > 1 ? "s" : ""} en attente. L'IA a vérifié chaque photo et la ville donne son avis : vous décidez.`
            : "Aucune proposition en attente."
        }
        icon={Inbox}
      >
        <Btn href={station_create_url} icon={MapPin} size="lg">
          Ajouter une station
        </Btn>
      </PageHeader>

      {rows.length === 0 && <EmptyState icon={Inbox} title="Aucun transport proposé" text="Les propositions des citoyens apparaîtront ici, avec l'avis de l'IA sur leur photo." />}

      {pending.length > 0 && (
        <section className="mb-8">
          <div className="mb-4">
            <Chips options={options} value={filter} onChange={setFilter} />
          </div>
          {shown.length === 0 ? (
            <p className="rounded-[1.5rem] border border-dashed border-line bg-paper/60 px-6 py-10 text-center text-sm text-muted">Aucune proposition dans cette catégorie.</p>
          ) : (
            <ul className="grid gap-4 xl:grid-cols-2">
              {shown.map((r) => (
                <ProposalCard key={r.id} r={r} />
              ))}
            </ul>
          )}
        </section>
      )}

      {done.length > 0 && (
        <Card className="overflow-hidden">
          <h2 className="px-6 pt-5 pb-2 font-serif text-2xl">Déjà traitées</h2>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead>
                <tr className="border-b border-line text-xs tracking-wide text-muted uppercase">
                  <th className="px-6 py-3 font-semibold">Transport</th>
                  <th className="px-4 py-3 font-semibold">Station</th>
                  <th className="px-4 py-3 font-semibold">Proposé par</th>
                  <th className="px-4 py-3 font-semibold">Date</th>
                  <th className="px-6 py-3 font-semibold">Décision</th>
                </tr>
              </thead>
              <tbody>
                {done.map((r) => {
                  const Icon = STATION_ICONS[r.type] || Bike;
                  return (
                    <tr key={r.id} className="border-b border-line/60 transition last:border-0 hover:bg-pale">
                      <td className="px-6 py-3 font-semibold">
                        <span className="flex items-center gap-2.5">
                          {r.photo ? <img src={r.photo} alt="" className="size-9 rounded-lg object-cover" /> : <Icon className="size-4 text-green" />}
                          {r.units} × {r.type_label}
                        </span>
                      </td>
                      <td className="px-4 py-3">{r.station}</td>
                      <td className="px-4 py-3 text-muted">{r.author}</td>
                      <td className="px-4 py-3 whitespace-nowrap text-muted">{fmtShort(r.date)}</td>
                      <td className="px-6 py-3">
                        <Badge tone={STATUS_TONE[r.status]} dot>
                          {r.status_label}
                        </Badge>
                        {r.reason && <p className="mt-1 max-w-72 text-xs text-muted">{r.reason}</p>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </>
  );
}

AdminTransports.layout = adminLayout;
