"use client";

import { useEffect, useState } from "react";

import { Button, Card, Empty, ErrorBox, Field, PageHeader, Spinner, Tags } from "@/components/ui";
import { api, json } from "@/lib/api";
import type { JobOffer, Page } from "@/lib/types";

export default function JobOffersPage() {
  const [offers, setOffers] = useState<JobOffer[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);

  useEffect(() => {
    api<Page<JobOffer>>("/job-offers?limit=50")
      .then((page) => {
        setOffers(page.items);
        setShowForm(page.items.length === 0);
      })
      .catch((e) => setError(e.message));
  }, []);

  async function create(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    setSaving(true);
    setError(null);
    try {
      const offer = await api<JobOffer>(
        "/job-offers",
        json({
          title: form.get("title"),
          company: form.get("company") || null,
          description: form.get("description"),
        }),
      );
      setOffers((list) => [offer, ...(list ?? [])]);
      formEl.reset();
      setShowForm(false);
      await analyze(offer.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function analyze(id: string) {
    setBusy(id);
    setError(null);
    try {
      const offer = await api<JobOffer>(`/job-offers/${id}/analyze`, { method: "POST" });
      setOffers((list) => list?.map((o) => (o.id === id ? offer : o)) ?? null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  async function remove(id: string) {
    if (!confirm("Delete this job offer?")) return;
    setBusy(id);
    try {
      await api(`/job-offers/${id}`, { method: "DELETE" });
      setOffers((list) => list?.filter((o) => o.id !== id) ?? null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <PageHeader
        title="Job offers"
        subtitle="Paste the offer you're preparing for. The AI extracts the skills the interview should focus on."
        action={!showForm && <Button onClick={() => setShowForm(true)}>Add a job offer</Button>}
      />
      <div className="space-y-4">
        <ErrorBox error={error} />
        {showForm && (
          <Card>
            <form onSubmit={create} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Job title" name="title" required maxLength={200} placeholder="AI Engineer Intern" />
                <Field label="Company (optional)" name="company" maxLength={200} />
              </div>
              <label className="block">
                <span className="text-sm font-medium text-slate-700">Description</span>
                <textarea
                  name="description"
                  required
                  minLength={20}
                  maxLength={20000}
                  rows={8}
                  placeholder="Paste the full job description…"
                  className="mt-1 block w-full rounded-lg border-0 px-3 py-2 text-slate-900 ring-1 ring-slate-300 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                />
              </label>
              <div className="flex gap-2">
                <Button type="submit" loading={saving}>
                  Save & analyze
                </Button>
                {offers && offers.length > 0 && (
                  <Button type="button" variant="secondary" onClick={() => setShowForm(false)}>
                    Cancel
                  </Button>
                )}
              </div>
            </form>
          </Card>
        )}
        {!offers ? (
          !error && <Spinner className="size-6 text-slate-400" />
        ) : offers.length === 0 ? (
          !showForm && <Empty>No job offer yet.</Empty>
        ) : (
          offers.map((offer) => (
            <Card key={offer.id}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="font-semibold">{offer.title}</h2>
                  {offer.company && <p className="text-sm text-slate-500">{offer.company}</p>}
                </div>
                <div className="flex gap-2">
                  <Button variant="secondary" loading={busy === offer.id} onClick={() => analyze(offer.id)}>
                    {offer.requirements ? "Re-analyze" : "Analyze"}
                  </Button>
                  <Button variant="danger" disabled={busy === offer.id} onClick={() => remove(offer.id)}>
                    Delete
                  </Button>
                </div>
              </div>
              {offer.requirements ? (
                <div className="mt-5 grid gap-5 sm:grid-cols-2">
                  <div>
                    <h3 className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">Required skills</h3>
                    <Tags items={offer.requirements.required_skills} tone="indigo" />
                    {offer.requirements.nice_to_have_skills.length > 0 && (
                      <>
                        <h3 className="mt-4 mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">Nice to have</h3>
                        <Tags items={offer.requirements.nice_to_have_skills} />
                      </>
                    )}
                  </div>
                  <div>
                    <h3 className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">Responsibilities</h3>
                    <ul className="list-disc space-y-1 pl-4 text-sm text-slate-600">
                      {offer.requirements.responsibilities.map((r) => (
                        <li key={r}>{r}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              ) : (
                <p className="mt-3 line-clamp-3 text-sm text-slate-600">
                  {busy === offer.id ? "The AI is reading the offer…" : offer.description}
                </p>
              )}
            </Card>
          ))
        )}
      </div>
    </>
  );
}
