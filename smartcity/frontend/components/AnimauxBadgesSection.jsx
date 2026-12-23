import { Award, Eye, HandHeart, HeartPulse, Lock, MessageCircle, Shield, Trophy } from "lucide-react";
import { Card, cn } from "../lib/ui";

const BADGE_ICONS = {
  shield: Shield,
  heart_pulse: HeartPulse,
  eye: Eye,
  hand_heart: HandHeart,
  message: MessageCircle,
};

const LEVEL_STYLES = {
  aucun: {
    pill: "bg-ink/5 text-muted",
    bar: "bg-ink/20",
    ring: "border-line bg-paper/70 opacity-80",
    iconBox: "bg-ink/5 text-muted",
  },
  bronze: {
    pill: "bg-[#f4c95d]/30 text-[#7a5a10]",
    bar: "bg-[#d99a16]",
    ring: "border-[#d99a16]/30 bg-paper",
    iconBox: "bg-[#f4c95d]/25 text-[#7a5a10]",
  },
  argent: {
    pill: "bg-slate-200 text-slate-700",
    bar: "bg-slate-500",
    ring: "border-slate-300 bg-paper",
    iconBox: "bg-slate-100 text-slate-700",
  },
  or: {
    pill: "bg-lime text-deep",
    bar: "bg-green",
    ring: "border-green/40 bg-mint/30",
    iconBox: "bg-lime text-deep",
  },
};

export default function AnimauxBadgesSection({ bilan, className, stacked = false }) {
  if (!bilan) return null;
  const { badges = [], leaderboard, points = 0 } = bilan;

  return (
    <section className={cn("mt-6 grid gap-6", !stacked && "lg:grid-cols-[1.45fr_1fr]", className)}>
      {/* Mes badges */}
      <Card className="p-6 sm:p-7">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="text-xs font-semibold tracking-[0.14em] text-green uppercase">Engagement citoyen</p>
            <h2 className="mt-1 flex items-center gap-2 font-serif text-2xl font-medium">
              <Award className="size-5 text-green" /> Mes badges
            </h2>
          </div>
          <span className="rounded-full bg-mint px-3.5 py-1.5 text-xs font-bold text-green tabular-nums">
            {points} pts
          </span>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          {badges.map((b) => {
            const Icon = BADGE_ICONS[b.icon] || Award;
            const st = LEVEL_STYLES[b.level] || LEVEL_STYLES.aucun;
            return (
              <div key={b.key} className={cn("flex flex-col gap-2.5 rounded-2xl border p-4 transition", st.ring)}>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <span className={cn("grid size-10 shrink-0 place-items-center rounded-xl", st.iconBox)}>
                      {b.unlocked ? <Icon className="size-5" /> : <Lock className="size-4" />}
                    </span>
                    <div>
                      <p className="font-semibold text-ink">{b.name}</p>
                      <p className="text-xs text-muted">{b.count} réalisé{b.count > 1 ? "s" : ""}</p>
                    </div>
                  </div>
                  <span className={cn("rounded-full px-2.5 py-0.5 text-[11px] font-semibold", st.pill)}>
                    {b.level_label}
                  </span>
                </div>

                {b.description && <p className="text-xs leading-relaxed text-ink/75">{b.description}</p>}
                {b.thresholds?.length === 3 && (
                  <p className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted">
                    {["Bronze", "Argent", "Or"].map((label, i) => (
                      <span
                        key={label}
                        className={cn(
                          "rounded-full px-2 py-0.5",
                          b.level_num > i ? (LEVEL_STYLES[["bronze", "argent", "or"][i]].pill) : "bg-ink/5",
                        )}
                      >
                        {label} {b.thresholds[i]}
                      </span>
                    ))}
                    {b.points_per_action != null && (
                      <span className="ml-auto font-semibold text-green">+{b.points_per_action} pts / action</span>
                    )}
                  </p>
                )}

                <div className="h-2 overflow-hidden rounded-full bg-ink/10">
                  <div className={cn("h-full rounded-full transition-all", st.bar)} style={{ width: `${b.progress_pct}%` }} />
                </div>
                <p className="text-[11px] text-muted">{b.progress_text}</p>
              </div>
            );
          })}
        </div>
      </Card>

      {/* Classement de mon quartier */}
      <Card className="p-6 sm:p-7">
        <div className="mb-4 flex items-start justify-between gap-2">
          <div>
            <p className="text-xs font-semibold tracking-[0.14em] text-green uppercase">
              {leaderboard?.scope === "quartier" ? "Mon quartier" : "Classement global"}
            </p>
            <h2 className="mt-1 flex items-center gap-2 font-serif text-2xl font-medium">
              <Trophy className="size-5 text-green" /> Classement de mon quartier
            </h2>
            <p className="mt-0.5 text-xs text-muted">{leaderboard?.district_name || "Toute la ville"}</p>
          </div>
        </div>

        {!leaderboard?.top?.length ? (
          <p className="rounded-2xl bg-pale/60 px-4 py-6 text-center text-sm text-muted">
            Aucun citoyen classé pour le moment.
          </p>
        ) : (
          <ul className="flex flex-col gap-2">
            {leaderboard.top.map((row) => (
              <li
                key={row.id}
                className={cn(
                  "flex items-center justify-between gap-3 rounded-2xl border px-4 py-3 text-sm",
                  row.is_me ? "border-green bg-mint/70 font-semibold ring-2 ring-green/30" : "border-line bg-pale/40",
                )}
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span className={cn("grid size-7 shrink-0 place-items-center rounded-full text-xs font-bold", row.rank === 1 ? "bg-lime text-deep" : "bg-ink/10 text-ink")}>
                    #{row.rank}
                  </span>
                  <div className="min-w-0">
                    <p className="truncate text-ink">
                      {row.name} {row.is_me && <span className="ml-1 text-xs text-green">(Vous)</span>}
                    </p>
                    <p className="text-[11px] font-normal text-muted">
                      {row.reports} signalement{row.reports > 1 ? "s" : ""} · {row.resolved} résolu{row.resolved > 1 ? "s" : ""}
                    </p>
                  </div>
                </div>
                <span className="shrink-0 font-bold text-green tabular-nums">{row.points} pts</span>
              </li>
            ))}

            {leaderboard.me && !leaderboard.top.some((r) => r.is_me) && (
              <li className="mt-2 flex items-center justify-between gap-3 rounded-2xl border border-green bg-mint/70 px-4 py-3 text-sm font-semibold">
                <span className="text-ink">#{leaderboard.me.rank} · {leaderboard.me.name} (Vous)</span>
                <span className="font-bold text-green tabular-nums">{leaderboard.me.points} pts</span>
              </li>
            )}
          </ul>
        )}
      </Card>
    </section>
  );
}
