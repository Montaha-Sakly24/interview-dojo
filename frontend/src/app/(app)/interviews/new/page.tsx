"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button, Card, ErrorBox, PageHeader, Spinner } from "@/components/ui";
import { api, json } from "@/lib/api";
import type { Document, Interview, JobOffer, Page } from "@/lib/types";

const selectClass =
  "mt-1 block w-full rounded-lg border-0 bg-white px-3 py-2 text-slate-900 ring-1 ring-slate-300 focus:ring-2 focus:ring-indigo-500 focus:outline-none";

export default function NewInterviewPage() {
  const router = useRouter();
  const [docs, setDocs] = useState<Document[] | null>(null);
  const [offers, setOffers] = useState<JobOffer[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  useEffect(() => {
    Promise.all([api<Page<Document>>("/documents?limit=50"), api<Page<JobOffer>>("/job-offers?limit=50")])
      .then(([d, o]) => {
        // Only analyzed inputs can drive an interview.
        setDocs(d.items.filter((doc) => doc.profile));
        setOffers(o.items.filter((offer) => offer.requirements));
      })
      .catch((e) => setError(e.message));
  }, []);

  async function start(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setStarting(true);
    setError(null);
    try {
      const interview = await api<Interview>(
        "/interviews",
        json({
          document_id: form.get("document_id") || null,
          job_offer_id: form.get("job_offer_id") || null,
          max_topics: Number(form.get("max_topics")),
        }),
      );
      router.push(`/interviews/${interview.id}`);
    } catch (e) {
      setError((e as Error).message);
      setStarting(false);
    }
  }

  return (
    <>
      <PageHeader title="New interview" subtitle="The Interviewer plans topics from your CV and the job offer." />
      <Card className="max-w-xl">
        {!docs || !offers ? (
          error ? <ErrorBox error={error} /> : <Spinner className="size-6 text-slate-400" />
        ) : (
          <form onSubmit={start} className="space-y-5">
            <label className="block">
              <span className="text-sm font-medium text-slate-700">CV</span>
              <select name="document_id" className={selectClass} defaultValue={docs[0]?.id ?? ""}>
                <option value="">No CV (general questions)</option>
                {docs.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.filename}
                  </option>
                ))}
              </select>
              {docs.length === 0 && (
                <span className="mt-1 block text-xs text-slate-500">
                  <Link href="/documents" className="text-indigo-600 hover:underline">Upload and analyze a CV</Link> for questions about your experience.
                </span>
              )}
            </label>
            <label className="block">
              <span className="text-sm font-medium text-slate-700">Job offer</span>
              <select name="job_offer_id" className={selectClass} defaultValue={offers[0]?.id ?? ""}>
                <option value="">No job offer (general interview)</option>
                {offers.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.title}
                    {o.company ? ` · ${o.company}` : ""}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="text-sm font-medium text-slate-700">Number of topics</span>
              <select name="max_topics" className={selectClass} defaultValue="3">
                {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => (
                  <option key={n} value={n}>
                    {n} {n === 1 ? "topic" : "topics"} {n === 3 ? "(about 10 minutes)" : ""}
                  </option>
                ))}
              </select>
              <span className="mt-1 block text-xs text-slate-500">
                Weak answers get a follow-up question, so expect up to twice as many questions.
              </span>
            </label>
            <ErrorBox error={error} />
            <Button type="submit" loading={starting}>
              {starting ? "Planning your interview…" : "Start the interview"}
            </Button>
          </form>
        )}
      </Card>
    </>
  );
}
