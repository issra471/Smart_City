// Cloche de notifications du citoyen : pastille des non lues, liste, et bulle à l'arrivée d'une nouvelle.
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, router, usePage } from "@inertiajs/react";
import { AnimatePresence, motion } from "motion/react";
import { Bell, BellRing, CheckCheck, Megaphone, Settings2, Vote, X } from "lucide-react";
import { REPORT_ICONS, cn, fmtRelative } from "../lib/ui";

const POLL_MS = 20000;

export function notifIcon(n) {
  if (n.type === "annonce") return Megaphone;
  if (n.type === "sondage") return Vote;
  if (n.icon === "plusieurs") return BellRing;
  return REPORT_ICONS[n.icon] || Bell;
}

function post(url, csrf) {
  return fetch(url, { method: "POST", headers: { "X-CSRFToken": csrf }, credentials: "same-origin" }).then((r) => r.json());
}

/** Une notification (liste de la cloche et page « Mes notifications »). */
export function NotifRow({ n, onOpen, compact = false }) {
  const Icon = notifIcon(n);
  return (
    <li>
      <button type="button" onClick={() => onOpen(n)} className={cn("flex w-full cursor-pointer items-start gap-3 rounded-2xl p-3 text-left transition hover:bg-pale", !n.read && "bg-mint/50")}>
        <span className={cn("grid shrink-0 place-items-center rounded-full", compact ? "size-9" : "size-10", n.type === "annonce" ? "bg-deep text-lime" : "bg-mint text-green")}>
          <Icon className="size-4" />
        </span>
        <span className="min-w-0 flex-1">
          <span className={cn("block text-sm leading-snug", !n.read && "font-semibold")}>{n.title}</span>
          {n.message && <span className="mt-0.5 block truncate text-xs text-muted">{n.message}</span>}
          <span className="mt-1 block text-[11px] text-muted">{fmtRelative(n.date)}</span>
        </span>
        {!n.read && <i className="mt-1.5 size-2.5 shrink-0 rounded-full bg-coral" aria-label="non lue" />}
      </button>
    </li>
  );
}

export function useOpenNotification(onDone) {
  const { csrf_token } = usePage().props;
  return useCallback(
    (n) => {
      const go = () => (onDone?.(), n.url && router.visit(n.url));
      if (n.read) return go();
      post(n.read_url, csrf_token).finally(go);
    },
    [csrf_token, onDone],
  );
}

export default function NotificationBell() {
  const { urls, csrf_token } = usePage().props;
  const [data, setData] = useState({ unread: 0, items: [] });
  const [open, setOpen] = useState(false);
  const [toasts, setToasts] = useState([]);
  const seen = useRef(null); // plus grand id déjà vu ; null = premier chargement (pas de bulle)

  const load = useCallback(() => {
    fetch(urls.notifications_etat, { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (!d) return;
        setData(d);
        const maxId = Math.max(0, ...d.items.map((n) => n.id));
        if (seen.current !== null) {
          const fresh = d.items.filter((n) => n.id > seen.current && !n.read && !n.silent).slice(0, 3);
          if (fresh.length) setToasts((t) => [...fresh, ...t].slice(0, 3));
        }
        seen.current = Math.max(seen.current ?? 0, maxId);
      })
      .catch(() => {});
  }, [urls.notifications_etat]);

  useEffect(() => {
    load();
    const t = setInterval(load, POLL_MS);
    const off = router.on("navigate", load);
    return () => (clearInterval(t), off());
  }, [load]);

  useEffect(() => {
    if (!toasts.length) return;
    const t = setTimeout(() => setToasts((all) => all.slice(0, -1)), 8000);
    return () => clearTimeout(t);
  }, [toasts]);

  const close = useCallback(() => (setOpen(false), load()), [load]);
  const openNotif = useOpenNotification(close);
  const allRead = () => post(urls.notifications_tout_lu, csrf_token).then(load);

  return (
    <>
      <button
        type="button"
        aria-label={`Notifications${data.unread ? ` : ${data.unread} non lue${data.unread > 1 ? "s" : ""}` : ""}`}
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="relative grid size-10 cursor-pointer place-items-center rounded-full bg-deep text-paper transition hover:bg-ink lg:bg-white/10 lg:hover:bg-white/20"
      >
        <Bell className={cn("size-[18px]", data.unread > 0 && "origin-top animate-bell")} />
        {data.unread > 0 && (
          <span className="absolute -top-1 -right-1 grid min-w-5 place-items-center rounded-full border-2 border-deep bg-coral px-1 text-[10px] leading-4 font-bold text-paper tabular-nums">
            {data.unread > 99 ? "99+" : data.unread}
          </span>
        )}
      </button>

      <AnimatePresence>
        {open && (
          <>
            <div className="fixed inset-0 z-[60]" onClick={() => setOpen(false)} aria-hidden="true" />
            <motion.div
              role="dialog"
              aria-label="Notifications"
              initial={{ opacity: 0, y: -8, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.2 }}
              className="fixed inset-x-3 top-16 z-[61] flex max-h-[min(34rem,calc(100vh-5rem))] flex-col overflow-hidden rounded-[1.5rem] border border-line bg-paper text-ink shadow-[0_24px_70px_rgb(11_42_35/0.25)] sm:right-4 sm:left-auto sm:w-[24rem] lg:top-5 lg:right-auto lg:left-[18.75rem]"
            >
              <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
                <p className="font-serif text-xl">Notifications</p>
                <div className="flex items-center gap-1">
                  {data.unread > 0 && (
                    <button type="button" onClick={allRead} className="flex cursor-pointer items-center gap-1 rounded-full px-2.5 py-1.5 text-xs font-semibold text-green hover:bg-mint">
                      <CheckCheck className="size-3.5" /> Tout lu
                    </button>
                  )}
                  <Link href={urls.notifications_preferences} onClick={() => setOpen(false)} aria-label="Réglages des notifications" className="grid size-8 place-items-center rounded-full text-muted hover:bg-pale hover:text-ink">
                    <Settings2 className="size-4" />
                  </Link>
                </div>
              </div>
              {data.items.length === 0 ? (
                <div className="px-6 py-10 text-center text-sm text-muted">
                  <Bell className="mx-auto mb-2 size-6 opacity-40" />
                  Rien pour l'instant. Vous serez prévenu des signalements dans vos quartiers.
                </div>
              ) : (
                <ul className="flex-1 overflow-y-auto p-2">
                  {data.items.map((n) => (
                    <NotifRow key={n.id} n={n} onOpen={openNotif} compact />
                  ))}
                </ul>
              )}
              <Link href={urls.notifications} onClick={() => setOpen(false)} className="border-t border-line py-3 text-center text-sm font-semibold text-green hover:bg-pale">
                Voir toutes les notifications
              </Link>
            </motion.div>
          </>
        )}
      </AnimatePresence>

      {/* Bulles à l'arrivée d'une notification */}
      <div className="pointer-events-none fixed top-16 right-3 z-[96] flex w-[min(22rem,calc(100vw-1.5rem))] flex-col gap-2 lg:top-5 lg:right-5" role="status" aria-live="polite">
        <AnimatePresence>
          {toasts.map((n) => {
            const Icon = notifIcon(n);
            return (
              <motion.div
                key={n.id}
                layout
                initial={{ opacity: 0, x: 40, scale: 0.95 }}
                animate={{ opacity: 1, x: 0, scale: 1 }}
                exit={{ opacity: 0, x: 40 }}
                className="pointer-events-auto flex items-start gap-3 rounded-2xl border border-line bg-paper p-3 text-ink shadow-[0_18px_50px_rgb(11_42_35/0.22)]"
              >
                <span className="grid size-9 shrink-0 place-items-center rounded-full bg-coral/15 text-[#b4532f]">
                  <Icon className="size-4" />
                </span>
                <button type="button" onClick={() => (setToasts((t) => t.filter((x) => x.id !== n.id)), openNotif(n))} className="min-w-0 flex-1 cursor-pointer text-left">
                  <span className="block text-sm leading-snug font-semibold">{n.title}</span>
                  {n.message && <span className="mt-0.5 block truncate text-xs text-muted">{n.message}</span>}
                </button>
                <button type="button" aria-label="Fermer" onClick={() => setToasts((t) => t.filter((x) => x.id !== n.id))} className="cursor-pointer p-1 text-muted hover:text-ink">
                  <X className="size-4" />
                </button>
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>
    </>
  );
}
