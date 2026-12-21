"use client";

import { useEffect, useRef, useState } from "react";

import { Button, Card, Empty, ErrorBox, PageHeader, Spinner, Tags } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type { Document, Page } from "@/lib/types";

export default function DocumentsPage() {
  const [docs, setDocs] = useState<Document[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [busy, setBusy] = useState<string | null>(null); // id of the CV being analyzed/deleted
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api<Page<Document>>("/documents?limit=50")
      .then((page) => setDocs(page.items))
      .catch((e) => setError(e.message));
  }, []);

  async function upload(file: File) {
    setUploading(true);
    setError(null);
    try {
      const body = new FormData();
      body.append("file", file);
      const doc = await api<Document>("/documents", { method: "POST", body });
      setDocs((list) => [doc, ...(list ?? [])]);
      await analyze(doc.id); // analyze right away: it's what the user wants next
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setUploading(false);
      if (input.current) input.current.value = "";
    }
  }

  async function analyze(id: string) {
    setBusy(id);
    setError(null);
    try {
      const doc = await api<Document>(`/documents/${id}/analyze`, { method: "POST" });
      setDocs((list) => list?.map((d) => (d.id === id ? doc : d)) ?? null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  async function remove(id: string) {
    if (!confirm("Delete this CV?")) return;
    setBusy(id);
    try {
      await api(`/documents/${id}`, { method: "DELETE" });
      setDocs((list) => list?.filter((d) => d.id !== id) ?? null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <PageHeader
        title="My CVs"
        subtitle="Upload a PDF, DOCX or TXT (5 MB max). The AI extracts your profile to tailor the interview."
        action={
          <>
            <input
              ref={input}
              type="file"
              accept=".pdf,.docx,.txt"
              className="hidden"
              onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])}
            />
            <Button onClick={() => input.current?.click()} loading={uploading}>
              {uploading ? "Uploading & analyzing…" : "Upload a CV"}
            </Button>
          </>
        }
      />
      <div className="space-y-4">
        <ErrorBox error={error} />
        {!docs ? (
          !error && <Spinner className="size-6 text-slate-400" />
        ) : docs.length === 0 ? (
          <Empty>No CV yet. Upload one to get questions based on your experience.</Empty>
        ) : (
          docs.map((doc) => (
            <Card key={doc.id}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="font-semibold">{doc.filename}</h2>
                  <p className="text-xs text-slate-500">Uploaded {formatDate(doc.created_at)}</p>
                </div>
                <div className="flex gap-2">
                  <Button variant="secondary" loading={busy === doc.id} onClick={() => analyze(doc.id)}>
                    {doc.profile ? "Re-analyze" : "Analyze"}
                  </Button>
                  <Button variant="danger" disabled={busy === doc.id} onClick={() => remove(doc.id)}>
                    Delete
                  </Button>
                </div>
              </div>
              {busy === doc.id && !doc.profile && (
                <p className="mt-4 text-sm text-slate-500">The AI is reading your CV, this takes about 30 seconds…</p>
              )}
              {doc.profile && (
                <div className="mt-5 grid gap-5 sm:grid-cols-2">
                  <div>
                    <p className="text-sm font-medium">{doc.profile.headline ?? "—"}</p>
                    <p className="text-xs text-slate-500 capitalize">Seniority: {doc.profile.seniority}</p>
                    <h3 className="mt-4 mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">Experience</h3>
                    <ul className="space-y-2 text-sm">
                      {doc.profile.experiences.map((exp, i) => (
                        <li key={i}>
                          <span className="font-medium">{exp.title}</span>
                          {exp.organization && <span className="text-slate-500"> · {exp.organization}</span>}
                          <p className="text-slate-600">{exp.summary}</p>
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div className="space-y-4">
                    <div>
                      <h3 className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">Skills</h3>
                      <Tags items={doc.profile.skills} tone="indigo" />
                    </div>
                    {doc.profile.education.length > 0 && (
                      <div>
                        <h3 className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">Education</h3>
                        <ul className="space-y-1 text-sm">
                          {doc.profile.education.map((ed, i) => (
                            <li key={i}>
                              {ed.degree}
                              {ed.institution && <span className="text-slate-500"> · {ed.institution}</span>}
                              {ed.year && <span className="text-slate-400"> ({ed.year})</span>}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {doc.profile.languages.length > 0 && (
                      <div>
                        <h3 className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">Languages</h3>
                        <Tags items={doc.profile.languages} />
                      </div>
                    )}
                  </div>
                </div>
              )}
            </Card>
          ))
        )}
      </div>
    </>
  );
}
