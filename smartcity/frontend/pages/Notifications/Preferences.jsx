// Mes quartiers et réglages de notifications.
import { useState } from "react";
import { Head, Link, router } from "@inertiajs/react";
import { ArrowLeft, LoaderCircle, MoonStar, Siren, SlidersHorizontal } from "lucide-react";
import QuartierPicker from "../../components/QuartierPicker";
import { appLayout } from "../../layouts/AppShell";
import { Btn, Card, PageHeader, REPORT_ICONS, cn } from "../../lib/ui";

function Toggle({ id, checked, onChange, icon: Icon, title, text }) {
  return (
    <label htmlFor={id} className="flex cursor-pointer items-start gap-4 rounded-2xl border border-line p-4 transition hover:border-ink/25">
      <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-mint text-green">
        <Icon className="size-5" />
      </span>
      <span className="flex-1">
        <span className="block font-semibold">{title}</span>
        <span className="block text-sm text-muted">{text}</span>
      </span>
      <input id={id} type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="peer sr-only" />
      <span aria-hidden="true" className={cn("relative mt-1 h-6 w-11 shrink-0 rounded-full transition peer-focus-visible:ring-4 peer-focus-visible:ring-green/20", checked ? "bg-green" : "bg-ink/15")}>
        <span className={cn("absolute top-0.5 size-5 rounded-full bg-paper shadow transition-all", checked ? "left-[1.375rem]" : "left-0.5")} />
      </span>
    </label>
  );
}

export default function Preferences({ quartiers, selected: initial, max, categories, selected_categories, urgent_only, quiet_night, list_url }) {
  const [selected, setSelected] = useState(initial);
  const [cats, setCats] = useState(selected_categories);
  const [urgent, setUrgent] = useState(urgent_only);
  const [night, setNight] = useState(quiet_night);
  const [busy, setBusy] = useState(false);
  const toggleCat = (c) => setCats((l) => (l.includes(c) ? l.filter((x) => x !== c) : [...l, c]));

  const save = () =>
    router.post(
      window.location.pathname,
      { quartiers: selected.join(","), categories: cats.join(","), urgences: urgent ? "1" : "0", nuit: night ? "1" : "0" },
      { forceFormData: true, preserveScroll: true, onStart: () => setBusy(true), onFinish: () => setBusy(false) },
    );

  return (
    <>
      <Head title="Mes quartiers" />
      <Link href={list_url} className="mb-5 inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-muted hover:bg-mint hover:text-ink">
        <ArrowLeft className="size-4" /> Notifications
      </Link>
      <PageHeader eyebrow="Mon compte" title="Mes quartiers" subtitle="Choisissez où vous voulez être prévenu, et de quoi." icon={SlidersHorizontal} />

      <div className="grid items-start gap-5 lg:grid-cols-[1.3fr_1fr]">
        <Card className="p-6">
          <h2 className="mb-4 font-serif text-2xl">Quartiers suivis</h2>
          <QuartierPicker quartiers={quartiers} selected={selected} onChange={setSelected} max={max} />
        </Card>

        <div className="flex flex-col gap-5">
          <Card className="p-6">
            <h2 className="font-serif text-2xl">Types de problèmes</h2>
            <p className="mt-1 mb-4 text-sm text-muted">{cats.length ? "Vous êtes prévenu seulement pour ceux-ci." : "Aucun choisi : vous êtes prévenu pour tous."}</p>
            <div className="flex flex-wrap gap-2">
              {categories.map((c) => {
                const Icon = REPORT_ICONS[c.value];
                const on = cats.includes(c.value);
                return (
                  <button
                    key={c.value}
                    type="button"
                    aria-pressed={on}
                    onClick={() => toggleCat(c.value)}
                    className={cn("flex cursor-pointer items-center gap-2 rounded-full border px-3.5 py-2 text-sm font-medium transition", on ? "border-deep bg-deep text-lime" : "border-line bg-paper hover:border-ink/30")}
                  >
                    {Icon && <Icon className="size-4" />} {c.label}
                  </button>
                );
              })}
            </div>
          </Card>

          <Card className="flex flex-col gap-3 p-6">
            <Toggle id="pref-urgent" checked={urgent} onChange={setUrgent} icon={Siren} title="Seulement les urgences" text="Ne prévenir que pour les signalements urgents de mes quartiers." />
            <Toggle id="pref-nuit" checked={night} onChange={setNight} icon={MoonStar} title="Nuit calme (22 h – 7 h)" text="La nuit, les notifications arrivent sans bulle à l'écran, sauf les urgences." />
          </Card>

          <Btn size="lg" onClick={save} disabled={busy} className="w-full">
            {busy && <LoaderCircle className="size-4 animate-spin" />} Enregistrer
          </Btn>
        </div>
      </div>
    </>
  );
}

Preferences.layout = appLayout;
