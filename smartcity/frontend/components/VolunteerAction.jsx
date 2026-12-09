// Boutons d'engagement volontaire (« Je m'en occupe » / « Je suis sur place » / « J'ai terminé »).
import { useState } from "react";
import { router, usePage } from "@inertiajs/react";
import { CheckCircle2, HandHeart, LoaderCircle, MapPinCheck } from "lucide-react";
import { cn } from "../lib/ui";

export default function VolunteerAction({ a, size = "sm", withMessage = false, className }) {
  const { auth, urls } = usePage().props;
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  if (!a.urgent || ["resolu", "rejete"].includes(a.status)) return null;
  if (auth.user?.is_staff) return null;

  const full = a.volunteer_count >= (a.volunteer_max || 3);
  const nextUrl = () => window.location.pathname + window.location.search;

  const engage = (customMsg) => {
    if (!auth.user) {
      return router.visit(`${urls.login}?next=${encodeURIComponent(window.location.pathname)}`);
    }
    const text = (customMsg !== undefined ? customMsg : message).trim();
    router.post(
      a.volunteer_url,
      { message: text, next: nextUrl() },
      {
        forceFormData: true,
        preserveScroll: true,
        onStart: () => setBusy(true),
        onFinish: () => setBusy(false),
        onSuccess: () => setMessage(""),
      },
    );
  };

  const finish = (e) => {
    e?.stopPropagation();
    if (!a.my_engagement?.finish_url) return;
    router.post(
      a.my_engagement.finish_url,
      { next: nextUrl() },
      {
        forceFormData: true,
        preserveScroll: true,
        onStart: () => setBusy(true),
        onFinish: () => setBusy(false),
      },
    );
  };

  if (a.my_engagement) {
    return (
      <button
        type="button"
        onClick={finish}
        disabled={busy}
        className={cn(
          "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-full border border-deep bg-deep font-semibold text-lime transition hover:bg-ink disabled:opacity-60",
          size === "sm" ? "px-3 py-1.5 text-[13px]" : "px-5 py-2.5 text-sm",
          className,
        )}
      >
        {busy ? <LoaderCircle className="size-3.5 animate-spin" /> : <CheckCircle2 className="size-3.5" />}
        J'ai terminé
      </button>
    );
  }

  if (full) {
    return withMessage ? (
      <p className="text-xs font-medium text-muted">Maximum de {a.volunteer_max || 3} volontaires actifs atteint.</p>
    ) : null;
  }

  if (!withMessage) {
    return (
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          engage("");
        }}
        disabled={busy}
        className={cn(
          "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-full border border-green/35 bg-mint font-semibold text-green transition hover:border-green hover:bg-green hover:text-paper disabled:opacity-60",
          "px-3 py-1.5 text-[13px]",
          className,
        )}
      >
        {busy ? <LoaderCircle className="size-3.5 animate-spin" /> : <HandHeart className="size-3.5" />}
        Je m'en occupe
      </button>
    );
  }

  return (
    <div className={cn("flex flex-col gap-2.5", className)}>
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={`vol-msg-${a.id}`} className="text-xs font-semibold text-muted">
          Message aux voisins (facultatif)
        </label>
        <span className="text-[11px] text-muted tabular-nums">{message.length}/200</span>
      </div>
      <input
        id={`vol-msg-${a.id}`}
        type="text"
        maxLength={200}
        value={message}
        onChange={(e) => setMessage(e.target.value)}
        placeholder="Ex. J'apporte de l'eau, j'arrive dans 5 min…"
        className="w-full rounded-2xl border border-line bg-paper px-3.5 py-2.5 text-sm outline-none transition focus:border-green focus:ring-4 focus:ring-green/10"
      />
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => engage()}
          disabled={busy}
          className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-green px-4 py-2.5 text-sm font-semibold text-paper shadow-[0_6px_18px_#087a5b33] transition hover:bg-dark disabled:opacity-60"
        >
          {busy ? <LoaderCircle className="size-4 animate-spin" /> : <HandHeart className="size-4" />}
          Je m'en occupe
        </button>
        <button
          type="button"
          onClick={() => engage(message.trim() || "Je suis sur place")}
          disabled={busy}
          className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-line bg-paper px-4 py-2.5 text-sm font-semibold text-ink transition hover:border-green hover:text-green disabled:opacity-60"
        >
          <MapPinCheck className="size-4 text-green" />
          Je suis sur place
        </button>
      </div>
    </div>
  );
}
