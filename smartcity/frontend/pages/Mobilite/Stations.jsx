// Me déplacer : carte des stations + réservation d'une balade d'une station vers une autre,
// avec les alertes trafic (bouchon, accident…) sur le parcours et le véhicule conseillé.
import { useEffect, useMemo, useRef, useState } from "react";
import { Head, router, usePage } from "@inertiajs/react";
import { AlertCircle, ArrowDown, Bike, CalendarCheck, Check, LayoutDashboard, Loader2, MapPin, Minus, Plus, RotateCcw, ShieldCheck, TriangleAlert } from "lucide-react";
import { AlertReporter, AlertRow } from "../../components/Alertes";
import AvailabilityForecast from "../../components/AvailabilityForecast";
import MobiliteAssistant from "../../components/MobiliteAssistant";
import { MapLocator, NearbyStrip, RAYONS } from "../../components/NearbyPanel";
import StationMap from "../../components/StationMap";
import { appLayout } from "../../layouts/AppShell";
import { alertEmoji, alertTitle, alertsOnRoute, delayFor, haversineKm, routeBetween, travelMinutes } from "../../lib/alertes";
import { Badge, Btn, Card, EmptyState, PageHeader, STATION_ICONS, STATUS_TONE, cn, fmtRelative } from "../../lib/ui";

const ARTICLE = { velo: "un vélo", trottinette: "une trottinette", scooter: "un scooter", bus: "le bus" };
const SUBJECT = { velo: "Le vélo", trottinette: "La trottinette", scooter: "Le scooter", bus: "Le bus" };
const SLOWED = { velo: "ralenti", trottinette: "ralentie", scooter: "ralenti", bus: "ralenti" };

/** Problèmes sur le parcours : temps de chaque véhicule disponible, et celui qui passe le mieux. */
function TrafficPanel({ hits, km, available, transport, onPick }) {
  const modes = [...new Map(available.map((t) => [t.type, t])).values()];
  const times = modes.map((t) => ({ t, min: travelMinutes(km, t.type, hits), delay: delayFor(t.type, hits) })).sort((a, b) => a.min - b.min);
  const best = times[0];
  const current = transport && times.find((x) => x.t.id === transport.id);

  if (!hits.length)
    return (
      <p className="mt-3 flex items-center gap-2 text-sm text-lime">
        <Check className="size-4" /> Aucun problème signalé sur votre parcours.
      </p>
    );

  return (
    <div className="mt-4 rounded-2xl border border-coral/50 bg-coral/15 p-4">
      <p className="flex items-center gap-2 font-semibold">
        <TriangleAlert className="size-4 text-coral" /> {hits.length === 1 ? "Un problème" : `${hits.length} problèmes`} sur votre parcours
      </p>
      <ul className="mt-2 flex flex-col gap-1 text-sm text-paper/85">
        {hits.map((a) => (
          <li key={a.id}>
            {alertEmoji(a)} {alertTitle(a)} <span className="text-paper/50">· {fmtRelative(a.date)}</span>
          </li>
        ))}
      </ul>
      {times.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {times.map(({ t, min, delay }) => {
            const Icon = STATION_ICONS[t.type] || Bike;
            const on = t.id === transport?.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => onPick(t)}
                className={cn("flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm transition", on ? "border-lime bg-lime text-deep" : "border-white/15 hover:bg-white/10")}
              >
                <Icon className="size-4" /> <b>{min} min</b>
                {delay ? <span className={cn("text-xs font-semibold", on ? "text-[#9b3b1c]" : "text-coral")}>+{delay}</span> : <Check className="size-3.5" />}
              </button>
            );
          })}
        </div>
      )}
      {current && best && best.t.id !== current.t.id && current.min - best.min >= 3 && (
        <div className="mt-3 border-t border-white/10 pt-3">
          <p className="text-sm text-paper/85">
            {SUBJECT[current.t.type]} est {SLOWED[current.t.type]} (+{current.delay} min). <b>{SUBJECT[best.t.type]} passe : {best.min} min.</b>
          </p>
          <Btn size="sm" variant="lime" arrow className="mt-2" onClick={() => onPick(best.t)}>
            Prendre {ARTICLE[best.t.type]}
          </Btn>
        </div>
      )}
    </div>
  );
}

function Stop({ letter, tone, label, station, hint }) {
  return (
    <div className="flex items-center gap-3">
      <span className={cn("grid size-10 shrink-0 place-items-center rounded-full font-bold", station ? tone : "border border-dashed border-white/25 text-paper/40")}>{letter}</span>
      <div className="min-w-0">
        <p className="text-[11px] font-semibold tracking-[0.14em] text-paper/50 uppercase">{label}</p>
        <p className={cn("truncate font-serif text-2xl leading-tight", !station && "text-paper/40")}>{station ? station.name : hint}</p>
      </div>
    </div>
  );
}

function Err({ list }) {
  return (list || []).map((e) => (
    <p key={e} role="alert" className="mt-2 flex items-start gap-1.5 text-[13px] font-medium text-coral">
      <AlertCircle className="mt-0.5 size-3.5 shrink-0" /> {e}
    </p>
  ));
}

/** Panneau de l'administrateur : la station choisie sur la carte et le lien vers sa gestion. */
function AdminPanel({ station: s, adminUrl }) {
  return (
    <div className="grain relative overflow-hidden rounded-[1.75rem] bg-deep p-6 text-paper sm:p-7">
      <div aria-hidden="true" className="absolute -top-24 -right-24 size-64 animate-blob rounded-full bg-green/50 blur-3xl" />
      <div className="relative">
        <p className="text-xs font-semibold tracking-[0.14em] text-lime uppercase">Administration</p>
        {s ? (
          <>
            <h2 className="mt-3 font-serif text-3xl leading-tight">{s.name}</h2>
            <p className="mt-1 text-sm text-paper/60">{s.address || "Adresse non renseignée"}</p>
            <ul className="mt-5 flex flex-col gap-2">
              {s.transports.length === 0 && <li className="text-sm text-paper/60">Aucun transport dans cette station.</li>}
              {s.transports.map((t) => {
                const Icon = STATION_ICONS[t.type] || Bike;
                return (
                  <li key={t.id} className="flex items-center gap-3 rounded-2xl bg-white/[0.07] px-4 py-2.5 text-sm">
                    <Icon className="size-4 text-lime" /> <span className="flex-1">{t.type_label}</span>
                    <b>{t.units}</b>
                    {t.maintenance > 0 && <span className="text-xs text-paper/50">+{t.maintenance} en maintenance</span>}
                  </li>
                );
              })}
            </ul>
            <Btn href={s.manage_url} variant="lime" size="lg" arrow className="mt-6 w-full">
              Gérer cette station
            </Btn>
          </>
        ) : (
          <>
            <h2 className="mt-3 font-serif text-3xl leading-tight">Vue de la ville</h2>
            <p className="mt-2 text-sm text-paper/65">Cliquez sur une station pour voir son stock. Les réservations sont faites par les citoyens ; vous les suivez depuis le tableau de gestion.</p>
            <Btn href={adminUrl} variant="lime" size="lg" arrow className="mt-6 w-full">
              Tableau de gestion
            </Btn>
          </>
        )}
      </div>
    </div>
  );
}

export default function Stations({ stations, form, proposals, propose_url, pending, admin_url, alertes, alerte_url, alert_types, alert_durations }) {
  const { auth, urls } = usePage().props;
  const admin = !!auth.user?.is_staff; // l'administration gère, elle ne réserve pas
  const [sel, setSel] = useState(null);
  const initial = Object.fromEntries(form.fields.map((f) => [f.name, f.value]));
  const [fromId, setFromId] = useState(Number(initial.depart) || null);
  const [toId, setToId] = useState(Number(initial.arrivee) || null);
  const [transportId, setTransportId] = useState(Number(initial.transport) || null);
  const [date, setDate] = useState(initial.date_depart || "");
  const [count, setCount] = useState(Number(initial.nombre) || 1);
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false); // masque les anciennes erreurs dès qu'on modifie la balade

  const errors = dirty ? {} : Object.fromEntries(form.fields.map((f) => [f.name, f.errors]));
  const from = stations.find((s) => s.id === fromId) || null;
  const to = stations.find((s) => s.id === toId) || null;
  const available = from ? from.transports.filter((t) => t.units > 0) : [];
  const transport = available.find((t) => t.id === transportId) || null;
  const [route, setRoute] = useState(null);
  const [reporting, setReporting] = useState(false);
  const [reportPos, setReportPos] = useState(null);

  // Parcours par les routes (ou en ligne droite sans Internet) dès que départ et arrivée sont choisis.
  useEffect(() => {
    setRoute(null);
    if (!from || !to) return;
    let alive = true;
    routeBetween(from, to).then((r) => alive && setRoute(r));
    return () => (alive = false);
  }, [from?.id, to?.id]);

  // Les alertes des autres citoyens apparaissent sans recharger la page.
  useEffect(() => {
    const t = setInterval(() => router.reload({ only: ["alertes"], preserveState: true, preserveScroll: true }), 20000);
    return () => clearInterval(t);
  }, []);

  const km = route ? route.km : from && to ? haversineKm(from, to) : 0;
  const hits = useMemo(() => alertsOnRoute(route?.points, alertes), [route, alertes]);
  const minutes = transport ? travelMinutes(km, transport.type, hits) : null;
  const pickTransport = (t) => (setTransportId(t.id), setCount((n) => Math.min(n, t.units)), setDirty(true));
  const closeReport = () => (setReporting(false), setReportPos(null));

  function pick(id) {
    if (reporting) return;
    if (admin) return setSel(id === sel ? null : id);
    setDirty(true);
    if (!fromId) return setFromId(id);
    if (id === fromId) return (setFromId(null), setToId(null), setTransportId(null));
    setToId(id === toId ? null : id);
  }
  // Position du citoyen (partagée par la carte, le panneau « Autour de moi » et l'assistant IA).
  const [me, setMe] = useState(null);
  const [radiusKm, setRadiusKm] = useState(3);
  const [locating, setLocating] = useState(false);
  const [geoError, setGeoError] = useState("");
  function locate() {
    if (!navigator.geolocation) return setGeoError("Votre navigateur ne permet pas la localisation.");
    setLocating(true), setGeoError("");
    navigator.geolocation.getCurrentPosition(
      (p) => (setMe({ lat: p.coords.latitude, lng: p.coords.longitude, accuracy: p.coords.accuracy, source: "gps" }), setLocating(false)),
      (err) => (setLocating(false), setGeoError(err.code === 1 ? "Localisation refusée : autorisez-la dans votre navigateur (icône à gauche de l'adresse)." : "Position introuvable pour le moment. Réessayez.")),
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 },
    );
  }
  const nearIds = useMemo(() => (me ? stations.filter((s) => haversineKm(me, s) <= radiusKm).map((s) => s.id) : []), [me, radiusKm, stations]);
  // L'assistant a cherché « autour de moi » : on affiche son rayon sur la carte.
  const showAssistantMap = (c) => setRadiusKm(RAYONS.includes(c.rayon_km) ? c.rayon_km : Math.max(1, Math.round(c.rayon_km)));
  function startHere(id) {
    setFromId(id), setToId(null), setTransportId(null), setDirty(true);
    formRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  // L'assistant IA a préparé une balade : on remplit le formulaire, le citoyen vérifie et confirme.
  const formRef = useRef(null);
  function applyProposal(p) {
    setFromId(p.depart), setToId(p.arrivee), setTransportId(p.transport), setDate(p.date_depart), setCount(p.nombre), setDirty(true);
    formRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  }
  function reset() {
    setFromId(null), setToId(null), setTransportId(null), setCount(1), setDirty(true);
  }
  function submit(e) {
    e.preventDefault();
    router.post(
      urls.mobilite,
      { depart: fromId || "", arrivee: toId || "", transport: transport?.id || "", date_depart: date, nombre: count },
      { forceFormData: true, preserveScroll: true, preserveState: true, onStart: () => setBusy(true), onFinish: () => (setBusy(false), setDirty(false)) },
    );
  }

  const totalUnits = stations.reduce((n, s) => n + s.units, 0);

  return (
    <>
      <Head title="Me déplacer" />
      <PageHeader eyebrow="Services citoyens" title="Me déplacer" subtitle="Choisissez une station de départ, puis une station d'arrivée, et réservez votre transport." icon={Bike}>
        {admin ? (
          <>
            <Btn href={urls.admin_transports} variant="soft" icon={ShieldCheck}>
              À approuver{pending > 0 && ` (${pending})`}
            </Btn>
            <Btn href={admin_url} icon={LayoutDashboard}>
              Tableau de gestion
            </Btn>
          </>
        ) : (
          <>
            <Btn href={urls.reservations} variant="ghost" icon={CalendarCheck}>
              Mes réservations
            </Btn>
            <Btn href={propose_url} variant="ghost" icon={Plus}>
              Proposer un transport
            </Btn>
          </>
        )}
      </PageHeader>

      {stations.length === 0 ? (
        <EmptyState icon={MapPin} title="Aucune station pour le moment." text="Les stations sont ajoutées par l'administration de la ville.">
          {auth.user?.is_staff && (
            <Btn href={urls.mobilite_create} icon={MapPin}>
              Ajouter une station
            </Btn>
          )}
        </EmptyState>
      ) : (
        <>
          <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-[1.35fr_1fr]">
            {/* Carte */}
            <Card className="overflow-hidden p-2">
              <div className="relative">
              <StationMap
                stations={stations}
                fromId={admin ? null : fromId}
                toId={admin ? null : toId}
                route={admin ? null : route?.points}
                alertes={alertes}
                hitIds={hits.map((a) => a.id)}
                onPick={pick}
                onMapClick={reporting ? (lat, lng) => setReportPos({ lat, lng }) : undefined}
                marker={reporting ? reportPos : null}
                markerLabel="Problème ici"
                me={me}
                radiusKm={me ? radiusKm : null}
                nearIds={nearIds}
                onMeMove={(lat, lng) => setMe({ lat, lng, source: "manuel", label: "Position ajustée" })}
                className="h-[24rem] rounded-[1.4rem] sm:h-[32rem]"
              />
              <MapLocator
                stations={stations}
                me={me}
                radiusKm={radiusKm}
                onRadius={setRadiusKm}
                onLocate={locate}
                onPlace={setMe}
                onClear={() => setMe(null)}
                locating={locating}
                error={geoError}
              />
              </div>
              <NearbyStrip stations={stations} me={me} radiusKm={radiusKm} onRadius={setRadiusKm} onStart={auth.user && !admin ? startHere : null} />
              <div className="px-2 pt-2">
                {reporting ? (
                  <AlertReporter position={reportPos} types={alert_types} durations={alert_durations} url={alerte_url} onClose={closeReport} />
                ) : auth.user ? (
                  <button type="button" onClick={() => setReporting(true)} className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-2xl border border-dashed border-coral/50 bg-coral/[0.06] py-3 text-sm font-semibold text-[#b4532f] transition hover:bg-coral/10">
                    <TriangleAlert className="size-4" /> Signaler un problème de circulation
                  </button>
                ) : null}
              </div>
              <p className="flex flex-wrap items-center gap-x-5 gap-y-1 px-4 py-3 text-xs text-muted">
                <span>
                  <b className="text-ink">{stations.length}</b> stations · <b className="text-ink">{totalUnits}</b> transports disponibles
                </span>
                {admin ? (
                  <>
                    <span className="flex items-center gap-1.5">
                      <i className="size-2.5 rounded-full bg-[#d99a16]" /> bientôt vide
                    </span>
                    <span className="flex items-center gap-1.5">
                      <i className="size-2.5 rounded-full bg-coral" /> vide
                    </span>
                  </>
                ) : (
                  <>
                    <span className="flex items-center gap-1.5">
                      <i className="size-2.5 rounded-full bg-deep" /> A = départ
                    </span>
                    <span className="flex items-center gap-1.5">
                      <i className="size-2.5 rounded-full bg-coral" /> B = arrivée
                    </span>
                  </>
                )}
              </p>
            </Card>

            {/* Administration : aperçu de la station choisie (pas de réservation) */}
            {admin && <AdminPanel station={stations.find((s) => s.id === sel)} adminUrl={admin_url} />}

            {/* Votre balade */}
            {!admin && <form ref={formRef} onSubmit={submit} noValidate className="grain relative overflow-hidden rounded-[1.75rem] bg-deep p-6 text-paper sm:p-7">
              <div aria-hidden="true" className="absolute -top-24 -right-24 size-64 animate-blob rounded-full bg-green/50 blur-3xl" />
              <div className="relative">
                <div className="flex items-center justify-between">
                  <p className="text-xs font-semibold tracking-[0.14em] text-lime uppercase">Votre balade</p>
                  {(from || to) && (
                    <button type="button" onClick={reset} className="flex cursor-pointer items-center gap-1.5 rounded-full px-2.5 py-1 text-xs text-paper/60 hover:bg-white/10 hover:text-paper">
                      <RotateCcw className="size-3" /> Recommencer
                    </button>
                  )}
                </div>

                <div className="mt-5 flex flex-col gap-2">
                  <Stop letter="A" tone="bg-lime text-deep" label="Départ" station={from} hint="Cliquez sur une station" />
                  <ArrowDown className="ml-3 size-4 text-paper/30" />
                  <Stop letter="B" tone="bg-coral text-paper" label="Arrivée" station={to} hint={from ? "Cliquez sur une autre station" : "Puis l'arrivée"} />
                </div>
                <Err list={errors.depart} />
                <Err list={errors.arrivee} />

                {from && to && (
                  <div className="mt-5 rounded-2xl bg-white/[0.07] px-4 py-3 text-sm text-paper/80">
                    {!route ? (
                      <span className="flex items-center gap-2 text-paper/60">
                        <Loader2 className="size-3.5 animate-spin" /> Calcul du parcours…
                      </span>
                    ) : (
                      <>
                        Environ <b className="text-paper">{km.toFixed(1).replace(".", ",")} km</b>
                        {minutes != null && (
                          <>
                            {" "}· <b className="text-paper">{minutes} min</b> en {transport.type_label.toLowerCase()}
                          </>
                        )}
                        <span className="block text-xs text-paper/45">{route.real ? "Par la route, durée approximative." : "À vol d'oiseau (parcours routier indisponible), durée approximative."}</span>
                        <TrafficPanel hits={hits} km={km} available={available} transport={transport} onPick={pickTransport} />
                      </>
                    )}
                  </div>
                )}

                {from && (
                  <div className="mt-6 border-t border-white/10 pt-5">
                    <p className="mb-2.5 text-sm font-semibold">Transport à {from.name}</p>
                    {available.length === 0 ? (
                      <p className="text-sm text-paper/55">Aucun transport disponible dans cette station pour le moment.</p>
                    ) : (
                      <div className="flex flex-wrap gap-2">
                        {available.map((t) => {
                          const Icon = STATION_ICONS[t.type] || Bike;
                          const on = t.id === transport?.id;
                          return (
                            <button
                              key={t.id}
                              type="button"
                              aria-pressed={on}
                              onClick={() => pickTransport(t)}
                              className={cn("flex cursor-pointer items-center gap-2 rounded-full border px-4 py-2.5 text-sm font-medium transition", on ? "border-lime bg-lime text-deep" : "border-white/15 hover:bg-white/10")}
                            >
                              <Icon className="size-4" /> {t.type_label}
                              <span className={cn("rounded-full px-1.5 text-[11px] font-bold", on ? "bg-deep/15" : "bg-white/10")}>{t.units}</span>
                            </button>
                          );
                        })}
                      </div>
                    )}
                    <Err list={errors.transport} />
                  </div>
                )}

                {from && to && transport && (
                  <div className="mt-5 grid gap-4 sm:grid-cols-[1fr_auto]">
                    <label className="block text-sm font-semibold">
                      Date et heure de départ
                      <input
                        type="datetime-local"
                        value={date}
                        onChange={(e) => (setDate(e.target.value), setDirty(true))}
                        className="mt-2 w-full rounded-2xl border border-white/15 bg-white/[0.07] px-4 py-3 text-[15px] font-normal text-paper outline-none [color-scheme:dark] focus:border-lime"
                      />
                      <Err list={errors.date_depart} />
                    </label>
                    <div className="text-sm font-semibold">
                      Nombre
                      <div className="mt-2 flex w-fit items-center gap-1 rounded-2xl border border-white/15 bg-white/[0.07] p-1">
                        <button type="button" aria-label="Diminuer" onClick={() => setCount((n) => Math.max(1, n - 1))} className="grid size-10 cursor-pointer place-items-center rounded-xl hover:bg-white/10">
                          <Minus className="size-4" />
                        </button>
                        <span className="w-8 text-center text-lg">{count}</span>
                        <button type="button" aria-label="Augmenter" onClick={() => setCount((n) => Math.min(transport.units, n + 1))} className="grid size-10 cursor-pointer place-items-center rounded-xl hover:bg-white/10">
                          <Plus className="size-4" />
                        </button>
                      </div>
                      <Err list={errors.nombre} />
                    </div>
                  </div>
                )}

                {from && transport && <AvailabilityForecast url={urls.mobilite_disponibilite} station={from.id} type={transport.type} date={date} count={count} />}

                <div className="mt-6">
                  {!auth.user ? (
                    <Btn href={`${urls.login}?next=${encodeURIComponent(urls.mobilite)}`} variant="lime" size="lg" arrow className="w-full">
                      Se connecter pour réserver
                    </Btn>
                  ) : (
                    <Btn type="submit" variant="lime" size="lg" arrow={!busy} disabled={busy || !from || !to || !transport} className="w-full">
                      {busy && <Loader2 className="size-4 animate-spin" />} Réserver la balade
                    </Btn>
                  )}
                </div>
              </div>
            </form>}
          </div>

          {/* Alertes trafic en cours */}
          {alertes.length > 0 && (
            <>
              <h2 className="mt-10 mb-1 flex items-center gap-2.5 font-serif text-2xl">
                Alertes trafic <span className="rounded-full bg-coral/15 px-2 py-0.5 font-sans text-xs font-bold text-[#b4532f]">{alertes.length}</span>
              </h2>
              <p className="mb-4 text-sm text-muted">Signalées par les usagers et la ville. Vous passez à côté ? Dites-nous si c'est toujours le cas.</p>
              <ul className="grid gap-2 md:grid-cols-2">
                {alertes.map((a) => (
                  <AlertRow key={a.id} a={a} canVote={!!auth.user && !admin} />
                ))}
              </ul>
            </>
          )}

          {/* Liste des stations */}
          <h2 className="mt-10 mb-4 font-serif text-2xl">Les stations</h2>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {stations.map((s) => {
              const role = s.id === fromId ? "from" : s.id === toId ? "to" : null;
              return (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => (admin ? router.visit(s.manage_url) : pick(s.id))}
                  className={cn(
                    "cursor-pointer rounded-[1.75rem] border bg-paper p-5 text-left transition hover:shadow-[0_18px_45px_#15362e17]",
                    role === "from" ? "border-deep ring-2 ring-deep" : role === "to" ? "border-coral ring-2 ring-coral" : "border-line",
                  )}
                >
                  <div className="flex items-start justify-between gap-3">
                    <h3 className="font-serif text-2xl leading-tight font-medium">{s.name}</h3>
                    {role && <Badge tone={role === "from" ? "ink" : "coral"}>{role === "from" ? "Départ" : "Arrivée"}</Badge>}
                  </div>
                  <p className="mt-1 flex items-center gap-1.5 text-sm text-muted">
                    <MapPin className="size-3.5 shrink-0" /> {s.address || "Adresse non renseignée"}
                  </p>
                  <div className="mt-4 flex flex-wrap gap-2 border-t border-line pt-4">
                    {s.transports.length === 0 && <span className="text-sm text-muted">Aucun transport pour le moment</span>}
                    {s.transports.map((t) => {
                      const Icon = STATION_ICONS[t.type] || Bike;
                      return (
                        <span key={t.id} className={cn("flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[13px] font-medium", t.units > 0 ? "bg-mint text-green" : "bg-ink/5 text-muted")}>
                          <Icon className="size-3.5" /> {t.units} {t.type_label.toLowerCase()}
                        </span>
                      );
                    })}
                  </div>
                </button>
              );
            })}
          </div>

          {/* Assistant IA : réservé aux citoyens connectés (l'administration ne réserve pas) */}
          {auth.user && !admin && <MobiliteAssistant onApply={applyProposal} position={me} onLocate={locate} locating={locating} onMap={showAssistantMap} />}

          {/* Mes propositions */}
          {proposals.length > 0 && (
            <>
              <h2 className="mt-10 mb-4 font-serif text-2xl">Mes propositions de transport</h2>
              <Card className="divide-y divide-line/70">
                {proposals.map((p) => {
                  const Icon = STATION_ICONS[p.type] || Bike;
                  return (
                    <div key={p.id} className="flex flex-wrap items-center gap-4 px-5 py-4">
                      <span className="grid size-10 place-items-center rounded-xl bg-mint text-green">
                        <Icon className="size-5" />
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="font-semibold">
                          {p.units} × {p.type_label} · {p.station}
                        </p>
                        <p className="text-xs text-muted">Proposé {fmtRelative(p.date)}</p>
                        {p.status === "refuse" && p.reason && <p className="mt-1 text-[13px] text-[#b4532f]">Motif : {p.reason}</p>}
                      </div>
                      <Badge tone={STATUS_TONE[p.status]} dot>
                        {p.status_label}
                      </Badge>
                    </div>
                  );
                })}
              </Card>
            </>
          )}
        </>
      )}
    </>
  );
}

Stations.layout = appLayout;
