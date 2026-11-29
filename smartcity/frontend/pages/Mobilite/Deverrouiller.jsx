// Page ouverte en scannant le QR d'une réservation avec un téléphone : le véhicule se déverrouille tout seul.
import { useEffect, useRef } from "react";
import { Head, router, usePage } from "@inertiajs/react";
import { motion } from "motion/react";
import { ArrowRight, Bike, CircleHelp, Clock3, Flag, LoaderCircle, Lock, LockOpen, RefreshCw, TriangleAlert } from "lucide-react";
import LogoMark from "../../components/LogoMark";
import { Elapsed, STATION_ICONS, cn, ease, fmtDateTime } from "../../lib/ui";

const LOOK = {
  pret: { icon: LoaderCircle, ring: "bg-white/10 text-lime", spin: true },
  deverrouille: { icon: LockOpen, ring: "bg-lime text-deep" },
  en_cours: { icon: LockOpen, ring: "bg-lime text-deep" },
  trop_tot: { icon: Clock3, ring: "bg-[#f4c95d]/30 text-[#f4c95d]" },
  trop_tard: { icon: TriangleAlert, ring: "bg-coral/25 text-coral" },
  annulee: { icon: Lock, ring: "bg-coral/25 text-coral" },
  terminee: { icon: Flag, ring: "bg-white/10 text-paper" },
  inconnu: { icon: CircleHelp, ring: "bg-white/10 text-paper" },
};

export default function Deverrouiller({ state, title, text, reservation: r }) {
  const { url } = usePage();
  const sent = useRef(false);
  const look = LOOK[state] || LOOK.inconnu;
  const Icon = (r && STATION_ICONS[r.type]) || Bike;

  // Le QR est valide maintenant : on déverrouille sans attendre de clic.
  useEffect(() => {
    if (state !== "pret" || sent.current) return;
    sent.current = true;
    setTimeout(() => router.post(url, {}, { preserveScroll: true }), 900);
  }, [state, url]);

  const heading = state === "pret" ? "Déverrouillage…" : state === "en_cours" ? "Vous êtes en route" : title;

  return (
    <div className="grain relative grid min-h-screen place-items-center overflow-hidden bg-deep px-4 py-10 text-paper">
      <Head title={heading} />
      <div aria-hidden="true" className={cn("absolute -top-32 left-1/2 size-[30rem] -translate-x-1/2 rounded-full blur-3xl transition-colors duration-700", state === "deverrouille" || state === "en_cours" ? "bg-lime/30" : "bg-green/40")} />

      <div className="relative w-full max-w-sm text-center">
        <div className="flex items-center justify-center gap-2 text-sm text-paper/70">
          <LogoMark tone="lime" className="size-7" /> Smart City · Mobilité
        </div>

        <motion.span
          key={state}
          initial={{ scale: 0.5, opacity: 0, rotate: -15 }}
          animate={{ scale: 1, opacity: 1, rotate: 0 }}
          transition={{ type: "spring", stiffness: 260, damping: 16 }}
          className={cn("mx-auto mt-10 grid size-32 place-items-center rounded-full", look.ring, state === "deverrouille" && "shadow-[0_0_80px_#c8f16980]")}
        >
          <look.icon className={cn("size-14", look.spin && "animate-spin")} />
        </motion.span>

        <motion.h1 key={`t-${state}`} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1, duration: 0.4, ease }} className="mt-8 font-serif text-4xl leading-tight">
          {heading}
        </motion.h1>
        {state === "pret" && <p className="mt-2 text-paper/70">Vérification de votre réservation</p>}
        {state !== "pret" && state !== "en_cours" && text && <p className="mx-auto mt-2 max-w-xs text-lg text-paper/75">{text}</p>}
        {state === "en_cours" && r?.started && (
          <p className="mt-3 text-paper/70">
            Depuis <Elapsed since={r.started} className="font-serif text-3xl text-lime" />
          </p>
        )}

        {r && (
          <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2, duration: 0.4, ease }} className="mt-8 rounded-3xl bg-white/[0.07] p-5 text-left">
            <p className="flex flex-wrap items-center gap-x-2 font-serif text-2xl leading-tight">
              {r.from} <ArrowRight className="size-5 text-lime" /> {r.to}
            </p>
            <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-paper/60">
              <span className="flex items-center gap-1.5">
                <Icon className="size-4" /> {r.units} {r.type_label.toLowerCase()}
              </span>
              <span>Départ {fmtDateTime(r.date)}</span>
            </p>
          </motion.div>
        )}

        {(state === "deverrouille" || state === "en_cours") && (
          <p className="mt-6 text-sm text-paper/60">À l'arrivée, terminez le trajet dans « Mes réservations ».</p>
        )}
        {state === "trop_tot" && (
          <button type="button" onClick={() => router.reload()} className="mx-auto mt-6 flex cursor-pointer items-center gap-2 rounded-full border border-white/15 px-5 py-2.5 text-sm hover:bg-white/10">
            <RefreshCw className="size-4" /> Actualiser
          </button>
        )}
      </div>
    </div>
  );
}
