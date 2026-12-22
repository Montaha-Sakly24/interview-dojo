"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Button, ButtonLink, Card, ErrorBox, ScoreBadge, ScoreBar, Spinner } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { CRITERIA, type DeliverySummary, type Report } from "@/lib/types";

export function ReportView() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<Report | null>(null);
  const [missing, setMissing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [generating, setGenerating] = useState(false);

  useEffect(() => {
    api<Report>(`/interviews/${id}/report`)
      .then(setReport)
      .catch((e) => (e instanceof ApiError && e.status === 404 ? setMissing(true) : setError(e.message)));
  }, [id]);

  async function generate() {
    setGenerating(true);
    setError(null);
    try {
      setReport(await api<Report>(`/interviews/${id}/report`, { method: "POST" }));
      setMissing(false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setGenerating(false);
    }
  }

  if (missing && !report) {
    return (
      <Card className="mx-auto max-w-xl text-center">
        <h1 className="text-lg font-semibold">No report yet</h1>
        <p className="mt-2 text-sm text-slate-500">The Coach writes it from the evaluations of every answer (about 10 seconds).</p>
        <div className="mt-5 space-y-3">
          <ErrorBox error={error} />
          <Button onClick={generate} loading={generating}>
            {generating ? "Writing your report…" : "Generate my report"}
          </Button>
        </div>
      </Card>
    );
  }
  if (!report) return error ? <ErrorBox error={error} /> : <Spinner className="size-6 text-slate-400" />;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <Link href={`/interviews/${id}`} className="text-sm text-indigo-600 hover:underline">
            ← Back to the interview
          </Link>
          <h1 className="mt-1 text-2xl font-semibold">Interview report</h1>
          <p className="text-sm text-slate-500">
            {formatDate(report.created_at)} · {report.answered} answers · {report.follow_ups} {report.follow_ups === 1 ? "follow-up" : "follow-ups"}
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={generate} loading={generating}>
            Regenerate
          </Button>
          <ButtonLink href="/interviews/new">Practice again</ButtonLink>
        </div>
      </div>
      <ErrorBox error={error} />

      <Card className="grid gap-6 sm:grid-cols-[auto_1fr] sm:items-center">
        <div className="text-center sm:pr-6 sm:border-r sm:border-slate-200">
          <p className="text-xs tracking-wide text-slate-500 uppercase">Overall</p>
          <p className="text-5xl font-semibold tabular-nums text-slate-900">{report.overall_score.toFixed(2)}</p>
          <p className="text-sm text-slate-400">out of 5</p>
        </div>
        <div className="space-y-3">
          {CRITERIA.map((c) => (
            <ScoreBar key={c} label={c} score={report.criteria_scores[c]} />
          ))}
        </div>
      </Card>

      <Card>
        <h2 className="mb-2 font-semibold">Coach summary</h2>
        <p className="text-slate-700">{report.summary}</p>
      </Card>

      <Card>
        <h2 className="mb-3 font-semibold">Scores by topic</h2>
        <ul className="divide-y divide-slate-100">
          {report.topic_scores.map((t) => (
            <li key={t.topic} className="flex items-center justify-between gap-4 py-2.5 text-sm">
              <span className="text-slate-700">
                {t.topic}
                <span className="ml-2 text-xs text-slate-400">
                  {t.questions} {t.questions === 1 ? "question" : "questions"}
                </span>
              </span>
              <ScoreBadge score={t.score} />
            </li>
          ))}
        </ul>
      </Card>

      <div className="grid gap-6 sm:grid-cols-2">
        <ListCard title="Strengths" items={report.strengths} marker="✓" tone="text-emerald-600" />
        <ListCard title="Priority improvements" items={report.improvements} marker="!" tone="text-rose-600" />
      </div>
      <ListCard title="Next steps" items={report.next_steps} marker="→" tone="text-indigo-600" />
      {report.delivery && <DeliveryCard delivery={report.delivery} />}
    </div>
  );
}

/** Voice and video interviews: how the answers were said. Separate from the scores above. */
function DeliveryCard({ delivery }: { delivery: DeliverySummary }) {
  const stats = [
    { label: "Pace", value: delivery.wpm ? `${delivery.wpm}` : "—", unit: "words/min", hint: "110–170 is easy to follow" },
    {
      label: "Filler words",
      value: delivery.fillers_per_minute !== null ? `${delivery.fillers_per_minute}` : "—",
      unit: "per minute",
      hint: delivery.top_fillers.length ? delivery.top_fillers.map((w) => `"${w}"`).join(", ") : "none detected",
    },
    {
      label: "Long pauses",
      value: `${delivery.long_pauses}`,
      unit: "of 2 s or more",
      hint: delivery.longest_pause ? `longest ${delivery.longest_pause} s` : "",
    },
  ];
  return (
    <Card>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-semibold">How you spoke</h2>
        <p className="text-xs text-slate-500">
          {delivery.answers} spoken {delivery.answers === 1 ? "answer" : "answers"} · measured from the audio, not part of the scores
        </p>
      </div>
      <dl className="grid gap-4 sm:grid-cols-3">
        {stats.map((s) => (
          <div key={s.label} className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs text-slate-500">{s.label}</dt>
            <dd className="mt-1">
              <span className="text-2xl font-semibold tabular-nums text-slate-900">{s.value}</span>{" "}
              <span className="text-xs text-slate-500">{s.unit}</span>
            </dd>
            {s.hint && <dd className="mt-1 text-xs text-slate-500">{s.hint}</dd>}
          </div>
        ))}
      </dl>
      {delivery.observations.length > 0 && (
        <ul className="mt-4 space-y-1.5 text-sm text-slate-700">
          {delivery.observations.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
      <p className="mt-3 text-xs text-slate-400">
        Speech recognition tends to drop hesitations, so the filler count is a minimum. Nothing is inferred from your face or
        tone of voice.
      </p>
    </Card>
  );
}

function ListCard({ title, items, marker, tone }: { title: string; items: string[]; marker: string; tone: string }) {
  return (
    <Card>
      <h2 className="mb-3 font-semibold">{title}</h2>
      <ul className="space-y-2 text-sm text-slate-700">
        {items.map((item) => (
          <li key={item} className="flex gap-2">
            <span className={`font-semibold ${tone}`}>{marker}</span>
            <span>{item}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
