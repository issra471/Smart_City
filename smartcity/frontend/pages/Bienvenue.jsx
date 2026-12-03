// Premier lancement : « Où habitez-vous ? ». Le citoyen choisit ses quartiers pour être prévenu de ce qui s'y passe.
import { useState } from "react";
import { Head, router, usePage } from "@inertiajs/react";
import { motion } from "motion/react";
import { ArrowRight, Bell, CheckCircle2, LoaderCircle, Wrench } from "lucide-react";
import LogoMark from "../components/LogoMark";
import QuartierPicker from "../components/QuartierPicker";
import { ease } from "../lib/ui";

const PROMESSES = [
  { icon: Bell, text: "Un nouveau problème est signalé près de chez vous" },
  { icon: Wrench, text: "Votre signalement est pris en charge" },
  { icon: CheckCircle2, text: "Un problème que vous suivez est réparé" },
];

export default function Bienvenue({ quartiers, selected: initial, max, next }) {
  const { auth } = usePage().props;
  const [selected, setSelected] = useState(initial);
  const [busy, setBusy] = useState(false);
  const send = (data) => router.post(window.location.pathname, { ...data, next }, { forceFormData: true, onStart: () => setBusy(true), onFinish: () => setBusy(false) });

  return (
    <div className="grain relative min-h-screen overflow-hidden bg-deep px-4 py-8 text-paper sm:px-8">
      <Head title="Bienvenue" />
      <div aria-hidden="true" className="absolute -top-40 -left-32 size-[34rem] animate-blob rounded-full bg-green/40 blur-3xl" />
      <div className="relative mx-auto grid max-w-6xl items-center gap-10 lg:grid-cols-[1fr_1.15fr]">
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6, ease }}>
          <div className="flex items-center gap-2.5">
            <LogoMark tone="lime" className="size-10" />
            <b className="tracking-tight">Smart City</b>
          </div>
          <h1 className="mt-10 font-serif text-5xl leading-[1.05] sm:text-6xl">
            Bienvenue{auth.user?.first_name ? ` ${auth.user.first_name}` : ""} !<br />
            <em className="text-lime">Où habitez-vous ?</em>
          </h1>
          <p className="mt-5 max-w-md text-lg text-paper/70">Choisissez votre quartier. Vous serez prévenu dès qu'il s'y passe quelque chose :</p>
          <ul className="mt-6 flex flex-col gap-3">
            {PROMESSES.map(({ icon: Icon, text }) => (
              <li key={text} className="flex items-center gap-3 text-paper/85">
                <span className="grid size-9 shrink-0 place-items-center rounded-full bg-white/10 text-lime">
                  <Icon className="size-4" />
                </span>
                {text}
              </li>
            ))}
          </ul>
        </motion.div>

        <motion.div initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15, duration: 0.6, ease }} className="rounded-[2rem] bg-paper p-5 text-ink sm:p-6">
          <QuartierPicker quartiers={quartiers} selected={selected} onChange={setSelected} max={max} mapClassName="h-72 sm:h-80" />
          <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-5">
            <button type="button" disabled={busy} onClick={() => send({ plus_tard: "1" })} className="cursor-pointer rounded-full px-4 py-2.5 text-sm text-muted hover:bg-pale hover:text-ink">
              Plus tard
            </button>
            <button
              type="button"
              disabled={busy || selected.length === 0}
              onClick={() => send({ quartiers: selected.join(",") })}
              className="group inline-flex cursor-pointer items-center gap-2 rounded-full bg-green px-6 py-3.5 font-semibold text-paper shadow-[0_6px_18px_#087a5b33] transition hover:bg-dark disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy && <LoaderCircle className="size-4 animate-spin" />}
              Suivre {selected.length > 1 ? `ces ${selected.length} quartiers` : "ce quartier"}
              <ArrowRight className="size-4 transition-transform group-hover:translate-x-1" />
            </button>
          </div>
        </motion.div>
      </div>
    </div>
  );
}
