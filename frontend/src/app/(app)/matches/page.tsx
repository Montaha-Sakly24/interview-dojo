"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button, Card, Empty, ErrorBox, PageHeader, Spinner } from "@/components/ui";
import { api, json } from "@/lib/api";
import { formatDate, LANGUAGE_LABELS } from "@/lib/format";
import type { Document, JobOffer, Language, MatchSummary, Page, SkillMatch } from "@/lib/types";

import { MatchScore } from "./match-ui";

const selectClass =
  "mt-1 block w-full rounded-lg border-0 bg-white px-3 py-2 text-slate-900 ring-1 ring-slate-300 focus:ring-2 focus:ring-indigo-500 focus:outline-none";

export default function MatchesPage() {
  const router = useRouter();
  const [docs, setDocs] = useState<Document[] | null>(null);
  const [offers, setOffers] = useState<JobOffer[] | null>(null);
  const [matches, setMatches] = useState<MatchSummary[] | null>(null);
  const [documentId, setDocumentId] = useState("");
  const [offerId, setOfferId] = useState("");
  const [language, setLanguage] = useState<Language>("en");
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api<Page<Document>>("/documents?limit=50"),
      api<Page<JobOffer>>("/job-offers?limit=50"),
      api<Page<MatchSummary>>("/matches?limit=50"),
    ])
      .then(([d, o, m]) => {
        const analyzedDocs = d.items.filter((doc) => doc.profile);
        const analyzedOffers = o.items.filter((offer) => offer.requirements);
        setDocs(analyzedDocs);
        setOffers(analyzedOffers);
        setMatches(m.items);
        if (analyzedDocs[0]) setDocumentId(analyzedDocs[0].id);
        if (analyzedOffers[0]) setOfferId(analyzedOffers[0].id);
      })
      .catch((e) => setError(e.message));
  }, []);

  async function analyze(event: React.FormEvent) {
    event.preventDefault();
    setAnalyzing(true);
    setError(null);
    try {
      const match = await api<SkillMatch>("/matches", json({ document_id: documentId, job_offer_id: offerId, language }));
      router.push(`/matches/${match.id}`);
    } catch (e) {
      setError((e as Error).message);
      setAnalyzing(false);
    }
  }

  if (!docs || !offers || !matches) return error ? <ErrorBox error={error} /> : <Spinner className="size-6 text-slate-400" />;

  const ready = docs.length > 0 && offers.length > 0;
  return (
    <div className="space-y-6">
      <PageHeader title="Skill match" subtitle="How well your CV fits a job offer, which skills are missing and what to practice." />

      <Card>
        {ready ? (
          <form onSubmit={analyze} className="grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
            <label className="block text-sm font-medium text-slate-700">
              CV
              <select className={selectClass} value={documentId} onChange={(e) => setDocumentId(e.target.value)}>
                {docs.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.filename}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-sm font-medium text-slate-700">
              Job offer
              <select className={selectClass} value={offerId} onChange={(e) => setOfferId(e.target.value)}>
                {offers.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.title}
                    {o.company ? ` · ${o.company}` : ""}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-sm font-medium text-slate-700">
              Language
              <select className={selectClass} value={language} onChange={(e) => setLanguage(e.target.value as Language)}>
                {Object.entries(LANGUAGE_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <div className="sm:col-span-3">
              <ErrorBox error={error} />
              <Button type="submit" loading={analyzing} className="mt-2">
                {analyzing ? "The Career Advisor is comparing…" : "Analyze the match"}
              </Button>
            </div>
          </form>
        ) : (
          <p className="text-sm text-slate-600">
            You need an analyzed{" "}
            <Link href="/documents" className="text-indigo-600 hover:underline">
              CV
            </Link>{" "}
            and an analyzed{" "}
            <Link href="/job-offers" className="text-indigo-600 hover:underline">
              job offer
            </Link>{" "}
            first.
          </p>
        )}
      </Card>

      <section>
        <h2 className="mb-3 font-semibold">Previous matches</h2>
        {matches.length === 0 ? (
          <Empty>No match yet. Pick a CV and an offer above.</Empty>
        ) : (
          <ul className="divide-y divide-slate-100 rounded-xl bg-white ring-1 ring-slate-200">
            {matches.map((m) => (
              <li key={m.id}>
                <Link href={`/matches/${m.id}`} className="flex items-center gap-4 px-4 py-3 hover:bg-slate-50">
                  <MatchScore score={m.score} size="sm" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium text-slate-900">{m.job_title}</p>
                    <p className="truncate text-xs text-slate-500">
                      {m.document_name} · {m.required_covered}/{m.required_total} required skills · {formatDate(m.updated_at)}
                    </p>
                  </div>
                  {m.stale && <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs text-amber-700">outdated</span>}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
