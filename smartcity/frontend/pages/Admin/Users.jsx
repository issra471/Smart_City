import { useEffect, useRef, useState } from "react";
import { Head, Link, router, usePage } from "@inertiajs/react";
import { AnimatePresence, motion } from "motion/react";
import { ArrowUpDown, Ban, ChartColumn, Check, CheckCircle2, ChevronDown, ChevronLeft, ChevronRight, Printer, Search, Users as UsersIcon } from "lucide-react";
import BanUserModal from "../../components/BanUserModal";
import { adminLayout } from "../../layouts/AppShell";
import { Avatar, Badge, Btn, Card, EmptyState, PageHeader, cn, ease, fmtDate, fmtShort } from "../../lib/ui";

const SORT_OPTIONS = [
  { value: "name_asc", label: "Nom (A → Z)" },
  { value: "name_desc", label: "Nom (Z → A)" },
  { value: "email_asc", label: "E-mail (A → Z)" },
  { value: "email_desc", label: "E-mail (Z → A)" },
  { value: "date_desc", label: "Inscription (plus récents)" },
  { value: "date_asc", label: "Inscription (plus anciens)" },
  { value: "last_login_desc", label: "Dernière connexion" },
  { value: "risk_desc", label: "Risque de faux compte" },
];

function SortMenu({ value, onChange }) {
  const [open, setOpen] = useState(false);
  const wrap = useRef(null);
  const current = SORT_OPTIONS.find((o) => o.value === value) || SORT_OPTIONS[0];

  useEffect(() => {
    if (!open) return;
    const onDown = (e) => {
      if (wrap.current && !wrap.current.contains(e.target)) setOpen(false);
    };
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={wrap} className="relative">
      <button
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label="Trier les utilisateurs"
        onClick={() => setOpen((v) => !v)}
        className={cn(
          "flex cursor-pointer items-center gap-2.5 rounded-full border border-line bg-paper px-4 py-3 text-sm font-medium text-ink transition hover:border-green/50",
          open && "border-green ring-4 ring-green/10",
        )}
      >
        <ArrowUpDown className="size-4 shrink-0 text-muted" />
        <span className="whitespace-nowrap">{current.label}</span>
        <ChevronDown className={cn("size-4 shrink-0 text-muted transition-transform duration-200", open && "rotate-180 text-green")} />
      </button>

      <AnimatePresence>
        {open && (
          <motion.ul
            role="listbox"
            initial={{ opacity: 0, y: 6, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 6, scale: 0.97 }}
            transition={{ duration: 0.18, ease }}
            className="absolute right-0 z-50 mt-2 w-64 origin-top-right rounded-3xl border border-line bg-paper p-1.5 shadow-xl"
          >
            {SORT_OPTIONS.map((o) => {
              const active = o.value === value;
              return (
                <li key={o.value}>
                  <button
                    type="button"
                    role="option"
                    aria-selected={active}
                    onClick={() => {
                      setOpen(false);
                      if (!active) onChange(o.value);
                    }}
                    className={cn(
                      "flex w-full cursor-pointer items-center justify-between gap-2 rounded-2xl px-3.5 py-2.5 text-left text-sm transition",
                      active ? "bg-mint font-semibold text-green" : "text-ink hover:bg-pale",
                    )}
                  >
                    <span>{o.label}</span>
                    {active && <Check className="size-4 shrink-0 text-green" />}
                  </button>
                </li>
              );
            })}
          </motion.ul>
        )}
      </AnimatePresence>
    </div>
  );
}

export default function Users({ users, query, sort = "name_asc", page }) {
  const { auth, urls } = usePage().props;
  const [q, setQ] = useState(query);
  const [banTarget, setBanTarget] = useState(null);
  const first = useRef(true);

  const fetchList = (nextQ, nextSort, nextPage) => {
    const params = {};
    if (nextQ) params.q = nextQ;
    if (nextSort && nextSort !== "name_asc") params.sort = nextSort;
    if (nextPage && nextPage > 1) params.page = nextPage;
    router.get(urls.admin_users, params, { preserveState: true, preserveScroll: true, replace: true });
  };

  // Recherche au fil de la frappe : Django refait la requête, la page ne se recharge pas.
  useEffect(() => {
    if (first.current) return void (first.current = false);
    const t = setTimeout(() => fetchList(q, sort), 300);
    return () => clearTimeout(t);
  }, [q]);

  const goto = (n) => fetchList(q, sort, n);

  const unban = (u) => {
    router.post(
      u.ban_url,
      { action: "unban", next: window.location.pathname + window.location.search },
      { preserveScroll: true },
    );
  };

  return (
    <>
      <Head title="Utilisateurs" />
      <PageHeader eyebrow="Gestion" title="Utilisateurs" subtitle={`${page.count} compte${page.count > 1 ? "s" : ""} ${query ? "trouvé" + (page.count > 1 ? "s" : "") : "au total"}.`} icon={UsersIcon}>
        <div className="flex w-full flex-wrap items-center gap-3 sm:w-auto print:hidden">
          <label className="relative min-w-0 flex-1 sm:w-72">
            <Search className="pointer-events-none absolute top-1/2 left-4 size-4 -translate-y-1/2 text-muted" />
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Nom, identifiant ou e-mail…"
              aria-label="Rechercher un utilisateur"
              className="w-full rounded-full border border-line bg-paper py-3 pr-4 pl-11 text-sm outline-none transition focus:border-green focus:ring-4 focus:ring-green/10"
            />
          </label>
          <SortMenu value={sort} onChange={(nextSort) => fetchList(q, nextSort)} />
          <Btn href={urls.admin_users_stats} variant="ghost" icon={ChartColumn}>
            Statistiques
          </Btn>
          <Btn variant="soft" icon={Printer} onClick={() => window.print()}>
            Exporter PDF
          </Btn>
        </div>
      </PageHeader>

      {users.length === 0 ? (
        <EmptyState icon={Search} title="Aucun utilisateur trouvé" text="Essayez un autre nom ou un autre e-mail." />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[780px] text-left text-sm">
              <thead>
                <tr className="border-b border-line text-xs tracking-wide text-muted uppercase">
                  <th className="px-6 py-4 font-semibold">Utilisateur</th>
                  <th className="px-4 py-4 font-semibold">E-mail</th>
                  <th className="px-4 py-4 font-semibold">Statut</th>
                  <th className="px-4 py-4 font-semibold">Rôle</th>
                  <th className="px-4 py-4 font-semibold">Dernière connexion</th>
                  <th className="px-4 py-4 font-semibold">Inscription</th>
                  <th className="px-6 py-4 text-right font-semibold print:hidden">Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => {
                  const isSelf = auth.user?.id === u.id || auth.user?.username === u.username;
                  return (
                    <tr key={u.id} className="group relative border-b border-line/60 transition last:border-0 hover:bg-pale">
                      <td className="px-6 py-3.5">
                        <Link href={u.detail_url} className="flex items-center gap-3 after:absolute after:inset-0">
                          <Avatar initials={u.name.slice(0, 2).toUpperCase()} className="size-10 text-xs" />
                          <span>
                            <b className="block font-semibold">{u.name}</b>
                            <span className="text-xs text-muted">@{u.username}</span>
                          </span>
                        </Link>
                      </td>
                      <td className="px-4 py-3.5 text-muted">{u.email || "—"}</td>
                      <td className="px-4 py-3.5">
                        {u.is_banned ? (
                          <div>
                            <Badge tone="coral" dot>
                              {u.ban_permanent ? "Banni (permanent)" : "Banni temporairement"}
                            </Badge>
                            {!u.ban_permanent && u.banned_until && (
                              <span className="mt-1 block text-[11px] text-muted">Jusqu'au {fmtShort(u.banned_until)}</span>
                            )}
                          </div>
                        ) : (
                          <Badge tone={u.is_active ? "green" : "muted"} dot>{u.is_active ? "Actif" : "Désactivé"}</Badge>
                        )}
                        {u.risque && u.risque.niveau !== "faible" && (
                          <span className={cn("mt-1 block text-[11px] font-semibold whitespace-nowrap", u.risque.niveau === "eleve" ? "text-[#b4532f]" : "text-muted")}>
                            Faux compte : {u.risque.label.toLowerCase()}
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3.5">{u.is_staff ? <Badge tone="ink">Staff</Badge> : <span className="text-muted">Citoyen</span>}</td>
                      <td className="px-4 py-3.5 text-muted">{u.last_login ? fmtShort(u.last_login) : "Jamais"}</td>
                      <td className="px-4 py-3.5 text-muted">{fmtDate(u.date_joined)}</td>
                      <td className="relative z-10 px-6 py-3.5 text-right print:hidden">
                        {!isSelf && (
                          u.is_banned ? (
                            <Btn variant="soft" size="sm" icon={CheckCircle2} onClick={() => unban(u)}>
                              Débannir
                            </Btn>
                          ) : (
                            <Btn variant="danger" size="sm" icon={Ban} onClick={() => setBanTarget(u)}>
                              Bannir
                            </Btn>
                          )
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {page.pages > 1 && (
            <div className="flex items-center justify-between border-t border-line px-6 py-4 text-sm print:hidden">
              <span className="text-muted">
                Page {page.number} sur {page.pages}
              </span>
              <div className="flex gap-2">
                {[[ChevronLeft, page.number - 1, "Page précédente"], [ChevronRight, page.number + 1, "Page suivante"]].map(([Icon, n, label]) => (
                  <button key={label} type="button" aria-label={label} disabled={n < 1 || n > page.pages} onClick={() => goto(n)} className={cn("grid size-10 cursor-pointer place-items-center rounded-full border border-line bg-paper hover:border-ink/30 disabled:cursor-not-allowed disabled:opacity-40")}>
                    <Icon className="size-4" />
                  </button>
                ))}
              </div>
            </div>
          )}
        </Card>
      )}

      <BanUserModal user={banTarget} onClose={() => setBanTarget(null)} />
    </>
  );
}

Users.layout = adminLayout;
