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
