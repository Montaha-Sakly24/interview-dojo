"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { ProgressChart } from "@/components/progress-chart";
import { ButtonLink, Card, Empty, ErrorBox, PageHeader, Spinner, StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { DIFFICULTY_LABELS, MODE_LABELS, TYPE_LABELS, formatDate } from "@/lib/format";
import type { InterviewSummary, LearningProgress, Page, Progress } from "@/lib/types";

export default function DashboardPage() {
  const [interviews, setInterviews] = useState<InterviewSummary[] | null>(null);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [learning, setLearning] = useState<LearningProgress | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api<Page<InterviewSummary>>("/interviews?limit=50"), api<Progress>("/reports/progress")])
      .then(([page, prog]) => {
        setInterviews(page.items);
        setProgress(prog);
      })
      .catch((e) => setError(e.message));
    // Optional: the dashboard still works if this fails.
    api<LearningProgress>("/learning/progress")
      .then(setLearning)
      .catch(() => setLearning(null));
  }, []);

  return (
    <>
      <PageHeader
        title="Dashboard"
        subtitle="Your interviews and how your scores evolve."
        action={<ButtonLink href="/interviews/new">Start an interview</ButtonLink>}
      />
      <ErrorBox error={error} />
      {!interviews || !progress ? (
        !error && <Spinner className="size-6 text-slate-400" />
      ) : (
        <div className="space-y-6">
          <ResumeBanner interviews={interviews} />
          {learning && learning.due > 0 && <ReviewBanner learning={learning} />}
          <div className="grid gap-4 sm:grid-cols-3">
            <Stat label="Average score" value={progress.average} />
            <Stat label="Best score" value={progress.best} />
            <Stat label="Trend (last vs first)" value={progress.trend} signed />
          </div>

          <Card>
            <h2 className="mb-4 font-semibold">Progress</h2>
            {progress.points.length ? (
              <ProgressChart progress={progress} />
            ) : (
              <Empty>Finish an interview and generate its report to see your progress here.</Empty>
            )}
          </Card>

          <Card>
            <h2 className="mb-4 font-semibold">Interviews</h2>
            {interviews.length ? (
              <ul className="divide-y divide-slate-100">
                {interviews.map((iv) => (
                  <li key={iv.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                    <div className="min-w-0">
                      <Link href={`/interviews/${iv.id}`} className="font-medium text-slate-900 hover:text-indigo-700">
                        {iv.topics.slice(0, 2).join(" · ") || "Interview"}
                        {iv.topics.length > 2 && ` +${iv.topics.length - 2}`}
                      </Link>
                      <p className="text-xs text-slate-500">
                        {formatDate(iv.created_at)} · {TYPE_LABELS[iv.interview_type]} ·{" "}
                        {DIFFICULTY_LABELS[iv.difficulty]} · {MODE_LABELS[iv.mode]}
                      </p>
                    </div>
                    <div className="flex items-center gap-3">
                      <StatusBadge status={iv.status} />
                      {iv.status === "in_progress" && (
                        <Link href={`/interviews/${iv.id}`} className="text-sm text-indigo-600 hover:underline">
                          Resume
                        </Link>
                      )}
                      {iv.status === "completed" && (
                        <Link href={`/interviews/${iv.id}/report`} className="text-sm text-indigo-600 hover:underline">
                          Report
                        </Link>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty>No interviews yet. Upload your CV, add a job offer, and start one.</Empty>
            )}
          </Card>
        </div>
      )}
    </>
  );
}

function Stat({ label, value, signed }: { label: string; value: number | null; signed?: boolean }) {
  const text = value === null ? "–" : `${signed && value > 0 ? "+" : ""}${value.toFixed(2)}`;
  return (
    <Card className="!p-4">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">{text}</p>
    </Card>
  );
}

/** Interviews are saved after every answer: an unfinished one can be picked up any time. */
function ResumeBanner({ interviews }: { interviews: InterviewSummary[] }) {
  const unfinished = interviews.find((iv) => iv.status === "in_progress");
  if (!unfinished) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-sky-50 p-4 ring-1 ring-sky-200">
      <div>
        <p className="font-medium text-sky-900">You have an unfinished interview</p>
        <p className="text-sm text-sky-800">
          {unfinished.topics.slice(0, 2).join(" · ")} · started {formatDate(unfinished.created_at)}
        </p>
      </div>
      <ButtonLink href={`/interviews/${unfinished.id}`}>Resume</ButtonLink>
    </div>
  );
}

function ReviewBanner({ learning }: { learning: LearningProgress }) {
  const due = learning.skills.filter((s) => s.due).map((s) => s.name);
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-indigo-50 px-4 py-3 ring-1 ring-indigo-200">
      <div className="min-w-0">
        <p className="font-medium text-indigo-900">
          {learning.due} {learning.due === 1 ? "skill is" : "skills are"} due for review
        </p>
        <p className="truncate text-sm text-indigo-700">{due.slice(0, 4).join(" · ")}</p>
      </div>
      <ButtonLink href="/progress">Review</ButtonLink>
    </div>
  );
}
