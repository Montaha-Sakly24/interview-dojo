import type { SkillLevel } from "@/lib/types";

export const LEVELS: Record<SkillLevel, { label: string; hint: string; className: string }> = {
  strong: { label: "Strong", hint: "Listed in your CV and used in an experience", className: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  basic: { label: "Basic", hint: "Listed or mentioned, but not shown in an experience", className: "bg-sky-50 text-sky-700 ring-sky-200" },
  partial: { label: "Partial", hint: "You have a related skill", className: "bg-amber-50 text-amber-800 ring-amber-200" },
  missing: { label: "Missing", hint: "No trace in your CV", className: "bg-rose-50 text-rose-700 ring-rose-200" },
};

function scoreTone(score: number) {
  if (score >= 75) return "text-emerald-700 ring-emerald-200 bg-emerald-50";
  if (score >= 50) return "text-sky-700 ring-sky-200 bg-sky-50";
  if (score >= 30) return "text-amber-800 ring-amber-200 bg-amber-50";
  return "text-rose-700 ring-rose-200 bg-rose-50";
}

/** The match score, as a percentage in a ring-coloured tile. */
export function MatchScore({ score, size = "lg" }: { score: number; size?: "sm" | "lg" }) {
  const box = size === "lg" ? "size-24 text-3xl" : "size-11 text-sm";
  return (
    <span className={`inline-flex shrink-0 items-center justify-center rounded-full font-semibold tabular-nums ring-2 ${box} ${scoreTone(score)}`}>
      {score}%
    </span>
  );
}

export function LevelBadge({ level }: { level: SkillLevel }) {
  const { label, hint, className } = LEVELS[level];
  return (
    <span title={hint} className={`rounded-md px-2 py-0.5 text-xs font-medium ring-1 ${className}`}>
      {label}
    </span>
  );
}
