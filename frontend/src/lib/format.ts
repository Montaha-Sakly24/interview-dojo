export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

/** Tailwind classes for a 1-5 score: red, amber, green. */
export function scoreColor(score: number): string {
  if (score >= 3.75) return "text-emerald-700 bg-emerald-50 ring-emerald-200";
  if (score >= 2.5) return "text-amber-700 bg-amber-50 ring-amber-200";
  return "text-rose-700 bg-rose-50 ring-rose-200";
}

export function barColor(score: number): string {
  if (score >= 3.75) return "bg-emerald-500";
  if (score >= 2.5) return "bg-amber-500";
  return "bg-rose-500";
}

export const TYPE_LABELS = {
  mixed: "Mixed",
  technical: "Technical",
  behavioral: "Behavioral",
  hr: "HR",
  situational: "Situational",
} as const;

export const DIFFICULTY_LABELS = { beginner: "Beginner", intermediate: "Intermediate", advanced: "Advanced" } as const;

export const MODE_LABELS = { practice: "Practice", realistic: "Realistic", timed: "Timed" } as const;

export const LANGUAGE_LABELS = { en: "English", fr: "Français" } as const;
