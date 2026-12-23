// Bilan écologique de la mobilité, mois par mois : à imprimer ou exporter pour le conseil municipal.
// Sprint 3 : l'IA rédige le rapport du mois pour le conseil (mobilite/ia/rapport.py), avec les emplacements conseillés
// pour de nouvelles stations (mobilite/ia/emplacements.py, page « Nouvelles stations »).
import { useEffect, useState } from "react";
import { Head, Link, router } from "@inertiajs/react";
import { ArrowDownRight, ArrowUpRight, CalendarClock, ChartColumn, Check, Copy, Download, Fuel, Info, Landmark, Leaf, LoaderCircle, MapPin, MapPinPlus, Printer, Route, Sparkles, Trees, Users } from "lucide-react";
import { Bars, HBar } from "../../components/Charts";
import { adminLayout } from "../../layouts/AppShell";
import { Btn, Card, STATION_ICONS, cn } from "../../lib/ui";

const SECTIONS = ["En bref", "Les chiffres", "Ce qui évolue", "Où ouvrir de nouvelles stations", "Proposition au conseil"];
const titreSection = (l) => SECTIONS.find((t) => l.trim().replace(/\s*:$/, "").toLowerCase() === t.toLowerCase());

/** Rapport du mois pour le conseil municipal : l'IA met en mots les chiffres du bilan et les emplacements conseillés. */
function RapportConseil({ url, month, monthLabel }) {
  const [state, setState] = useState({ status: "idle", text: "", ia: false });
  const [shown, setShown] = useState(0);
  const [copied, setCopied] = useState(false);

  useEffect(() => setState({ status: "idle", text: "", ia: false }), [month]);
  useEffect(() => {
    if (!state.text) return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return setShown(state.text.length);
    setShown(0);
    const t = setInterval(() => setShown((n) => (n >= state.text.length ? (clearInterval(t), n) : n + 5)), 16);
    return () => clearInterval(t);
  }, [state.text]);

  const write = () => {
    setState({ status: "loading", text: "", ia: false });
    fetch(`${url}?mois=${encodeURIComponent(month)}`, { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then((r) => r.json())
      .then((d) => setState({ status: d.erreur ? "error" : "done", text: d.texte || d.erreur || "", ia: !!d.ia }))
      .catch(() => setState({ status: "error", text: "L'IA n'est pas joignable pour le moment. Réessayez dans un instant.", ia: false }));
  };
  const copy = () => navigator.clipboard?.writeText(state.text).then(() => (setCopied(true), setTimeout(() => setCopied(false), 1800)));
  const print = () => {
    document.body.classList.add("imprimer-rapport");
    window.addEventListener("afterprint", () => document.body.classList.remove("imprimer-rapport"), { once: true });
    window.print();
  };

  const done = state.status === "done";
  const lines = state.text.slice(0, shown).split("\n").filter((l) => l.trim());
  return (
    <section id="rapport" className="rounded-[1.75rem] border border-line bg-paper p-6 sm:p-8">
      <div className="flex flex-wrap items-start justify-between gap-3 print:hidden">
        <div>
          <h2 className="flex items-center gap-2.5 font-serif text-2xl">
            <Landmark className="size-5 text-green" /> Rapport pour le conseil municipal
          </h2>
          <p className="mt-0.5 max-w-xl text-sm text-muted">L'IA met en mots les chiffres du bilan et les emplacements conseillés pour de nouvelles stations. Elle n'invente aucun chiffre.</p>
        </div>
        {done && (
          <div className="flex gap-2">
            <Btn size="sm" variant="ghost" icon={copied ? Check : Copy} onClick={copy}>
              {copied ? "Copié" : "Copier"}
            </Btn>
            <Btn size="sm" variant="ghost" icon={Printer} onClick={print}>
              Imprimer le rapport
            </Btn>
          </div>
        )}
      </div>

      {state.status === "idle" && (
        <button type="button" onClick={write} className="mt-6 inline-flex cursor-pointer items-center gap-2 rounded-full bg-deep px-5 py-3 text-sm font-semibold text-paper transition hover:bg-green">
          <Sparkles className="size-4 text-lime" /> Rédiger le rapport de {monthLabel.toLowerCase()}
        </button>
      )}
      {state.status === "loading" && (
        <div className="mt-6 space-y-2.5" aria-live="polite">
          <p className="flex items-center gap-2 text-sm text-muted">
            <LoaderCircle className="size-4 animate-spin text-green" /> L'IA rédige le rapport…
          </p>
          {[60, 92, 84, 70, 88].map((w, i) => (
            <div key={i} className="h-3 animate-pulse rounded-full bg-ink/[0.06]" style={{ width: `${w}%` }} />
          ))}
        </div>
      )}
      {(done || state.status === "error") && (
        <article className="mx-auto mt-6 max-w-3xl" aria-live="polite">
          {state.status === "error" ? (
            <p className="text-[#b4532f]">
              {state.text}{" "}
              <button type="button" onClick={write} className="cursor-pointer font-semibold underline">
                Réessayer
              </button>
            </p>
          ) : (
            <>
              <p className="mb-5 border-b border-line pb-3 text-[11px] font-semibold tracking-[0.16em] text-green uppercase">Ville · Service de la mobilité · Note au conseil municipal</p>
              {lines.map((l, i) => {
                const titre = titreSection(l);
                const puce = l.match(/^\s*[-•]\s*(.*)$/);
                const num = l.match(/^\s*(\d+)[.)]\s*(.*)$/);
                if (i === 0) return <h3 key={i} className="font-serif text-3xl leading-tight">{l.trim()}</h3>;
                if (titre) return <h4 key={i} className="mt-6 mb-2 text-xs font-bold tracking-[0.14em] text-green uppercase">{titre}</h4>;
                if (puce)
                  return (
                    <p key={i} className="flex gap-2.5 py-0.5 font-serif text-[17px] leading-relaxed">
                      <i className="mt-3 size-1.5 shrink-0 rounded-full bg-green" /> {puce[1]}
                    </p>
                  );
                if (num)
                  return (
                    <p key={i} className="my-2 flex gap-3 rounded-2xl bg-pale/70 px-4 py-3 text-[15px] leading-snug">
                      <span className="grid size-6 shrink-0 place-items-center rounded-full bg-deep text-xs font-bold text-lime">{num[1]}</span> <span>{num[2]}</span>
                    </p>
                  );
                return (
                  <p key={i} className="font-serif text-[17px] leading-relaxed text-ink/90">
                    {l.trim()}
                  </p>
                );
              })}
              <p className="mt-6 flex items-center gap-1.5 border-t border-line pt-3 text-xs text-muted">
                {state.ia ? <Sparkles className="size-3.5 text-green" /> : <Info className="size-3.5" />}
                {state.ia ? "Rédigé par l'IA à partir des chiffres de la ville : relisez avant de l'envoyer." : "IA indisponible : rapport composé automatiquement à partir des chiffres de la ville."}
              </p>
            </>
          )}
        </article>
      )}
    </section>
  );
}

/** Aperçu des emplacements conseillés, avec un lien vers l'analyse complète. */
function EmplacementsApercu({ items, url }) {
  return (
    <section className="grain relative overflow-hidden rounded-[1.75rem] bg-deep p-6 text-paper print:hidden">
      <h2 className="relative flex items-center gap-2.5 font-serif text-2xl">
        <MapPinPlus className="size-5 text-lime" /> Où ouvrir de nouvelles stations ?
      </h2>
      <p className="relative mt-0.5 text-sm text-paper/60">Des lieux réels notés selon les critères de la ville et les trajets des 90 derniers jours.</p>
      {items.length === 0 ? (
        <p className="relative mt-5 text-sm text-paper/70">Aucun emplacement à proposer pour le moment.</p>
      ) : (
        <ol className="relative mt-5 space-y-2.5">
          {items.map((e) => (
            <li key={e.rang} className="flex gap-3 rounded-2xl bg-paper/[0.07] px-3.5 py-3">
              <span className="grid size-7 shrink-0 place-items-center rounded-full bg-lime font-serif text-deep">{e.rang}</span>
              <span className="min-w-0 text-sm leading-snug">
                <b className="block">{e.lieu}</b>
                <span className="text-paper/60">
                  {e.trajets_concernes} · {e.note_sur_100}/100
                </span>
              </span>
            </li>
          ))}
        </ol>
      )}
      <Link href={url} className="relative mt-5 inline-flex items-center gap-2 rounded-full bg-lime px-4 py-2.5 text-sm font-semibold text-deep transition hover:brightness-105">
        Voir l'analyse et la carte <ArrowUpRight className="size-4" />
      </Link>
    </section>
  );
}

const fmt = (n) => Number(n).toLocaleString("fr-FR");

function Change({ value, unit = "%", suffix = "vs mois précédent" }) {
  if (value == null) return <p className="mt-2 text-xs text-paper/40">premier mois</p>;
  const up = value >= 0;
  const Icon = up ? ArrowUpRight : ArrowDownRight;
  return (
    <p className={cn("mt-2 flex items-center gap-1 text-xs font-semibold", up ? "text-lime" : "text-coral")}>
      <Icon className="size-3.5" />
      {up ? "+" : ""}
      {fmt(value)}
      {unit} <span className="font-normal text-paper/50">{suffix}</span>
    </p>
  );
}

function Hero({ icon: Icon, value, unit, label, change }) {
  return (
    <div className="rounded-[1.5rem] bg-white/[0.07] p-5">
      <Icon className="size-5 text-lime" />
      <p className="mt-4 font-serif text-5xl leading-none tabular-nums">
        {value}
        <span className="ml-1 font-sans text-lg text-paper/60">{unit}</span>
      </p>
      <p className="mt-1.5 text-sm text-paper/70">{label}</p>
      {change}
    </div>
  );
}

export default function Bilan({ month, month_label, months, totals, changes, series, modes, green_station, assumptions, en_cours, emplacements, urls }) {
  const setMonth = (m) => router.get(window.location.pathname, { mois: m }, { preserveScroll: true, preserveState: true, replace: true });
  const selected = series.findIndex((s) => s.key === month);
  const maxMode = Math.max(1, ...modes.map((m) => m.km));
  const trees = String(totals.trees).replace(".", ",");
  // Mois en cours : on compare à la même période du mois précédent (un mois commencé contre un mois complet n'a pas de sens).
  const fair = en_cours?.variation_pourcent;
  const suffix = en_cours ? `vs ${en_cours.periode_comparee}` : "vs mois précédent";

  return (
    <>
      <Head title={`Bilan mobilité verte · ${month_label}`} />
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="mb-1.5 flex items-center gap-2 text-xs font-semibold tracking-[0.14em] text-green uppercase">
            <Leaf className="size-4" /> Smart City · Mobilité
          </p>
          <h1 className="font-serif text-4xl leading-[1.05] font-medium tracking-tight sm:text-5xl">Bilan mobilité verte</h1>
          <p className="mt-2 text-muted">{month_label}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2 print:hidden">
          <select
            id="bilan-mois"
            value={month}
            onChange={(e) => setMonth(e.target.value)}
            aria-label="Mois du bilan"
            className="cursor-pointer rounded-full border border-line bg-paper px-4 py-2.75 text-sm font-semibold outline-none focus:border-green"
          >
            {months.map((m) => (
              <option key={m.value} value={m.value}>
                {m.label}
              </option>
            ))}
          </select>
          <Btn variant="ghost" icon={Printer} onClick={() => window.print()}>
            Imprimer
          </Btn>
          <Btn href={urls.export} external download icon={Download}>
            Exporter CSV
          </Btn>
        </div>
      </header>

      {en_cours && (
        <p className="mb-4 flex flex-wrap items-center gap-x-2 gap-y-1 rounded-[1.25rem] border border-line bg-paper px-4 py-3 text-sm print:hidden">
          <CalendarClock className="size-4 text-green" />
          <b>Mois en cours, au {en_cours.jusqu_au}.</b>
          <span className="text-muted">
            Comparaison à date égale ({en_cours.periode_comparee}). À ce rythme, le mois finirait vers <b className="text-ink">{fmt(en_cours.projection_fin_de_mois.co2)} kg de CO₂</b> évités pour{" "}
            {fmt(en_cours.projection_fin_de_mois.trajets)} trajets.
          </span>
        </p>
      )}

      {/* Les grands chiffres */}
      <section className="grain relative overflow-hidden rounded-[2rem] bg-deep p-6 text-paper [-webkit-print-color-adjust:exact] [print-color-adjust:exact] sm:p-8">
        <div aria-hidden="true" className="absolute -top-24 -right-24 size-72 rounded-full bg-green/50 blur-3xl print:hidden" />
        <div className="relative grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Hero icon={Route} value={fmt(totals.km)} unit="km" label="parcourus en mobilité verte" change={<Change value={fair ? fair.km : changes.km} suffix={suffix} />} />
          <Hero icon={Leaf} value={fmt(totals.co2)} unit="kg" label="de CO₂ évités" change={<Change value={fair ? fair.co2 : changes.co2} suffix={suffix} />} />
          <Hero icon={Fuel} value={fmt(totals.fuel)} unit="L" label="d'essence économisés" />
          <Hero icon={Trees} value={trees} unit="" label="arbres équivalents (1 an)" />
        </div>
        <p className="relative mt-6 max-w-3xl font-serif text-2xl leading-snug sm:text-3xl">
          « En {month_label.split(" ")[0].toLowerCase()}, les habitants ont parcouru <b className="text-lime">{fmt(totals.km)} km</b> en mobilité verte et évité <b className="text-lime">{fmt(totals.co2)} kg de CO₂</b>, autant que ce qu'absorbent{" "}
          <b className="text-lime">{trees} arbres</b> en un an. »
        </p>
      </section>

      <div className="mt-5 grid items-start gap-5 lg:grid-cols-[1.4fr_1fr]">
        <Card className="p-6">
          <h2 className="font-serif text-2xl">CO₂ évité par mois</h2>
          <p className="mb-5 text-sm text-muted">En kg, sur les 6 derniers mois. Survolez une barre pour le détail.</p>
          <Bars
            values={series.map((s) => s.co2)}
            labels={series.map((s) => s.label)}
            tips={series.map((s) => `${s.label} : ${fmt(s.co2)} kg CO₂ · ${fmt(s.km)} km · ${s.trips} trajets`)}
            highlight={selected}
            height="h-56"
            ariaLabel="CO₂ évité par mois sur les 6 derniers mois"
          />
          <table className="sr-only">
            <caption>CO₂ évité et km parcourus par mois</caption>
            <thead>
              <tr>
                <th>Mois</th>
                <th>CO₂ évité (kg)</th>
                <th>Km</th>
                <th>Trajets</th>
              </tr>
            </thead>
            <tbody>
              {series.map((s) => (
                <tr key={s.key}>
                  <td>{s.label}</td>
                  <td>{s.co2}</td>
                  <td>{s.km}</td>
                  <td>{s.trips}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>

        <Card className="p-6">
          <h2 className="font-serif text-2xl">Répartition par véhicule</h2>
          <p className="mb-5 text-sm text-muted">Part des km parcourus.</p>
          {modes.length === 0 ? (
            <p className="text-sm text-muted">Aucun trajet terminé ce mois-ci.</p>
          ) : (
            <ul className="flex flex-col gap-4">
              {modes.map((m, i) => (
                <HBar key={m.type} icon={STATION_ICONS[m.type]} label={m.label} value={m.km} display={`${m.share} %`} max={maxMode} strong={i === 0} sub={`${fmt(m.km)} km`} />
              ))}
            </ul>
          )}
        </Card>
      </div>

      <div className="mt-5 grid gap-5 sm:grid-cols-3">
        <Card className="p-6">
          <Users className="size-5 text-green" />
          <p className="mt-3 font-serif text-4xl tabular-nums">{totals.citizens}</p>
          <p className="text-sm text-muted">citoyens actifs (au moins un trajet)</p>
          {changes.citizens != null && (
            <p className={cn("mt-1 text-xs font-semibold", changes.citizens >= 0 ? "text-green" : "text-[#b4532f]")}>
              {changes.citizens >= 0 ? "+" : ""}
              {changes.citizens} par rapport au mois précédent
            </p>
          )}
        </Card>
        <Card className="p-6">
          <ChartColumn className="size-5 text-green" />
          <p className="mt-3 font-serif text-4xl tabular-nums">{fmt(totals.trips)}</p>
          <p className="text-sm text-muted">trajets terminés</p>
          {(fair ? fair.trajets : changes.trips) != null && (
            <p className={cn("mt-1 text-xs font-semibold", (fair ? fair.trajets : changes.trips) >= 0 ? "text-green" : "text-[#b4532f]")}>
              {(fair ? fair.trajets : changes.trips) >= 0 ? "+" : ""}
              {fair ? fair.trajets : changes.trips} % {en_cours ? `par rapport au ${en_cours.periode_comparee.replace("du ", "")}` : "par rapport au mois précédent"}
            </p>
          )}
        </Card>
        <Card className="p-6">
          <MapPin className="size-5 text-green" />
          <p className="mt-3 font-serif text-3xl leading-tight">{green_station ? green_station.name : "—"}</p>
          <p className="text-sm text-muted">station la plus verte{green_station && ` · ${fmt(green_station.km)} km au départ`}</p>
        </Card>
      </div>

      <div className="mt-5 grid items-start gap-5 lg:grid-cols-[1.7fr_1fr]">
        <RapportConseil url={urls.rapport} month={month} monthLabel={month_label} />
        <EmplacementsApercu items={emplacements} url={urls.emplacements} />
      </div>

      <section className="mt-5 rounded-[1.5rem] border border-dashed border-line p-5 text-sm text-muted">
        <h2 className="mb-2 font-semibold text-ink">Hypothèses de calcul</h2>
        <ul className="list-disc space-y-1 pl-5">
          {assumptions.map((a) => (
            <li key={a}>{a}</li>
          ))}
        </ul>
        <p className="mt-3 print:hidden">
          Pour le détail de l'usage (heures de pointe, pannes…), voir les{" "}
          <Link href={urls.stats} className="font-semibold text-green underline-offset-2 hover:underline">
            statistiques
          </Link>
          .
        </p>
      </section>
    </>
  );
}

Bilan.layout = adminLayout;
