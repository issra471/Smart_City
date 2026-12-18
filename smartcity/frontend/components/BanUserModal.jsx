import { useEffect, useState } from "react";
import { router } from "@inertiajs/react";
import { AnimatePresence, motion } from "motion/react";
import { Ban, Clock, Loader2, ShieldOff, X } from "lucide-react";
import { Btn, cn, ease } from "../lib/ui";

function toLocalInputValue(date) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function addHours(hours) {
  return toLocalInputValue(new Date(Date.now() + hours * 3600 * 1000));
}

const PRESETS = [
  { label: "24 heures", hours: 24 },
  { label: "3 jours", hours: 72 },
  { label: "7 jours", hours: 168 },
  { label: "30 jours", hours: 720 },
];

export default function BanUserModal({ user, onClose, nextUrl }) {
  const [banType, setBanType] = useState("partial");
  const [until, setUntil] = useState(() => addHours(24));
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!user) return;
    setBanType("partial");
    setUntil(addHours(24));
    setReason("");
    setReasonError("");
    const onKey = (e) => e.key === "Escape" && !busy && onClose();
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [user, busy, onClose]);

  function submit(e) {
    e.preventDefault();
    if (!user) return;
    if (!reason.trim()) {
      setReasonError("Le motif est obligatoire");
      return;
    }
    router.post(
      user.ban_url,
      {
        action: "ban",
        ban_type: banType,
        banned_until: banType === "partial" ? until : "",
        reason,
        next: nextUrl || window.location.pathname + window.location.search,
      },
      {
        preserveScroll: true,
        onStart: () => setBusy(true),
        onFinish: () => setBusy(false),
        onSuccess: () => onClose(),
      },
    );
  }

  return (
    <AnimatePresence>
      {user && (
        <div className="fixed inset-0 z-[90] grid place-items-end sm:place-items-center sm:p-6" role="dialog" aria-modal="true" aria-labelledby="ban-title">
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => !busy && onClose()} className="absolute inset-0 bg-deep/60 backdrop-blur-sm" />
          <motion.div
            initial={{ opacity: 0, y: 40, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 40, scale: 0.97 }}
            transition={{ duration: 0.35, ease }}
            className="no-scrollbar relative max-h-[92vh] w-full max-w-lg overflow-y-auto rounded-t-[2rem] bg-cream p-6 shadow-2xl sm:rounded-[2rem] sm:p-8"
          >
            <div className="mb-5 flex items-start justify-between gap-4">
              <div className="flex items-center gap-4">
                <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-coral/15 text-[#b4532f]">
                  <Ban className="size-5" />
                </span>
                <div>
                  <h2 id="ban-title" className="font-serif text-3xl leading-tight">Bannir @{user.username}</h2>
                  <p className="text-sm text-muted">Choisissez la durée et le motif de la sanction.</p>
                </div>
              </div>
              <button type="button" aria-label="Fermer la fenêtre" disabled={busy} onClick={onClose} className="grid size-10 shrink-0 cursor-pointer place-items-center rounded-full bg-ink/5 hover:bg-ink/10 disabled:opacity-50">
                <X className="size-4" />
              </button>
            </div>

            <form onSubmit={submit} className="flex flex-col gap-5">
              <div>
                <p className="mb-2 text-sm font-semibold">Type de bannissement</p>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => setBanType("partial")}
                    className={cn(
                      "flex cursor-pointer items-center justify-center gap-2 rounded-2xl border px-4 py-3 text-sm font-semibold transition",
                      banType === "partial" ? "border-green bg-green text-paper" : "border-line bg-paper text-ink hover:border-green/50",
                    )}
                  >
                    <Clock className="size-4" /> Temporaire
                  </button>
                  <button
                    type="button"
                    onClick={() => setBanType("permanent")}
                    className={cn(
                      "flex cursor-pointer items-center justify-center gap-2 rounded-2xl border px-4 py-3 text-sm font-semibold transition",
                      banType === "permanent" ? "border-[#b4532f] bg-[#b4532f] text-paper" : "border-line bg-paper text-ink hover:border-coral",
                    )}
                  >
                    <ShieldOff className="size-4" /> Permanent
                  </button>
                </div>
              </div>

              {banType === "partial" && (
                <div>
                  <label htmlFor="ban-until" className="mb-2 block text-sm font-semibold">
                    Banni jusqu'au
                  </label>
                  <div className="mb-2.5 flex flex-wrap gap-2">
                    {PRESETS.map((p) => (
                      <button
                        key={p.label}
                        type="button"
                        onClick={() => setUntil(addHours(p.hours))}
                        className="cursor-pointer rounded-full border border-line bg-paper px-3 py-1.5 text-xs font-semibold text-ink transition hover:border-green hover:bg-mint/50"
                      >
                        {p.label}
                      </button>
                    ))}
                  </div>
                  <input
                    id="ban-until"
                    type="datetime-local"
                    required
                    min={toLocalInputValue(new Date())}
                    value={until}
                    onChange={(e) => setUntil(e.target.value)}
                    className="w-full rounded-2xl border border-line bg-paper px-4 py-3 text-[15px] text-ink outline-none transition focus:border-green focus:ring-4 focus:ring-green/10"
                  />
                </div>
              )}

              <div>
                <label htmlFor="ban-reason" className="mb-2 block text-sm font-semibold">
                  Motif <span className="text-coral">*</span>
                </label>
                <input
                  id="ban-reason"
                  type="text"
                  maxLength={255}
                  value={reason}
                  onChange={(e) => {
                    setReason(e.target.value);
                    if (reasonError) setReasonError("");
                  }}
                  aria-invalid={!!reasonError}
                  aria-describedby={reasonError ? "ban-reason-error" : undefined}
                  placeholder="Ex : Non-respect des règles de la plateforme"
                  className={cn(
                    "w-full rounded-2xl border bg-paper px-4 py-3 text-[15px] text-ink outline-none transition placeholder:text-muted/60 focus:ring-4",
                    reasonError ? "border-[#b4532f] focus:ring-coral/20" : "border-line focus:border-green focus:ring-green/10",
                  )}
                />
                {reasonError && (
                  <p id="ban-reason-error" role="alert" className="mt-2 text-sm font-medium text-[#b4532f]">
                    {reasonError}
                  </p>
                )}
              </div>

              <div className="mt-2 flex flex-wrap items-center justify-end gap-3">
                <Btn variant="ghost" disabled={busy} onClick={onClose}>
                  Annuler
                </Btn>
                <Btn type="submit" variant="danger" disabled={busy}>
                  {busy ? <Loader2 className="size-4 animate-spin" /> : <Ban className="size-4" />}
                  {banType === "permanent" ? "Bannir définitivement" : "Confirmer la suspension"}
                </Btn>
              </div>
            </form>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
