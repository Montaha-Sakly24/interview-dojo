"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button, ButtonLink, Card, Empty, ErrorBox, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { DIFFICULTY_LABELS, formatDate } from "@/lib/format";
import type { InterviewPreset, LearningProgress, MasteryLevel, ReviewPlan, SkillProgress } from "@/lib/types";

const LEVELS: Record<MasteryLevel, { label: string; badge: string; bar: string }> = {
  weak: { label: "Weak", badge: "bg-rose-50 text-rose-700 ring-rose-200", bar: "bg-rose-500" },
  developing: { label: "Developing", badge: "bg-amber-50 text-amber-800 ring-amber-200", bar: "bg-amber-500" },
  strong: { label: "Strong", badge: "bg-emerald-50 text-emerald-700 ring-emerald-200", bar: "bg-emerald-500" },
};

const TREND = { up: "↑ improving", down: "↓ slipping", flat: "→ steady" } as const;

export default function ProgressPage() {
  const router = useRouter();
  const [progress, setProgress] = useState<LearningProgress | null>(null);
  const [plan, setPlan] = useState<ReviewPlan | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api<LearningProgress>("/learning/progress"), api<ReviewPlan>("/learning/review")])
      .then(([p, r]) => {
        setProgress(p);
        setPlan(r);
      })
      .catch((e) => setError(e.message));
  }, []);

  function startReview() {
    if (!plan) return;
    const preset: InterviewPreset = { focusTopics: plan.focus_topics, difficulty: plan.difficulty };
    sessionStorage.setItem("dojo:interview-preset", JSON.stringify(preset));
    router.push("/interviews/new");
  }

  if (!progress || !plan) return error ? <ErrorBox error={error} /> : <Spinner className="size-6 text-slate-400" />;

  return (
    <div className="space-y-6">
      <PageHeader title="Progress" subtitle="Your level in every skill practiced in interviews, and what to review next." />

      {progress.answered === 0 ? (
        <Card className="text-center">
          <Empty>Answer a few interview questions and your skills will appear here.</Empty>
          <div className="mt-4">
            <ButtonLink href="/interviews/new">Start an interview</ButtonLink>
          </div>
        </Card>
      ) : (
        <>
          <ReviewCard plan={plan} onStart={startReview} />

          <Card>
            <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="font-semibold">Skills</h2>
              <p className="text-xs text-slate-500">
                {progress.answered} answers · recent answers count more · weakest first
              </p>
            </div>
            {progress.skills.length ? (
              <ul className="divide-y divide-slate-100">
                {progress.skills.map((s) => (
                  <SkillRow key={s.key} skill={s} />
                ))}
              </ul>
            ) : (
              <Empty>No skill recognized yet: questions are tagged with the skills of the job or of your CV.</Empty>
            )}
          </Card>

          <Card>
            <h2 className="mb-3 font-semibold">How you answer</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              {progress.criteria.map((c) => (
                <MasteryBar key={c.name} label={c.name} mastery={c.mastery} level={c.level} />
              ))}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}

function ReviewCard({ plan, onStart }: { plan: ReviewPlan; onStart: () => void }) {
  if (plan.items.length === 0) {
    return (
      <Card className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-semibold">Nothing to review today</h2>
          <p className="text-sm text-slate-500">
            {plan.next_review_at ? `Next review: ${formatDate(plan.next_review_at)}.` : "Keep practicing."} Weak skills come
            back after a day, developing ones after 3 days, strong ones after a week.
          </p>
        </div>
      </Card>
    );
  }
  return (
    <Card className="space-y-4 ring-indigo-200">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-semibold">
            {plan.items.length} {plan.items.length === 1 ? "skill" : "skills"} due for review
          </h2>
          <p className="text-sm text-slate-500">
            A short interview on these topics, at {DIFFICULTY_LABELS[plan.difficulty].toLowerCase()} level.
          </p>
        </div>
        <Button onClick={onStart}>Start a review interview</Button>
      </div>
      <ul className="space-y-3">
        {plan.items.map(({ skill, questions }) => (
          <li key={skill.key} className="rounded-lg bg-slate-50 p-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium text-slate-900">{skill.name}</span>
              <LevelBadge level={skill.level} />
              <span className="text-xs text-slate-500">{skill.mastery.toFixed(2)}/5</span>
            </div>
            {questions.length > 0 && (
              <ul className="mt-2 space-y-1 text-sm text-slate-600">
                {questions.map((q) => (
                  <li key={q.id}>
                    <span className="text-slate-400">Practice:</span> {q.text}
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function SkillRow({ skill }: { skill: SkillProgress }) {
  return (
    <li className="grid gap-2 py-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium text-slate-900">{skill.name}</span>
          <LevelBadge level={skill.level} />
          {skill.due && <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-xs text-indigo-700">review due</span>}
        </div>
        <p className="mt-0.5 text-xs text-slate-500">
          {skill.answers} {skill.answers === 1 ? "answer" : "answers"}
          {!skill.confident && " (first impression)"}
          {skill.trend && ` · ${TREND[skill.trend]}`} · last practiced {formatDate(skill.last_practiced)}
          {!skill.due && ` · next review ${formatDate(skill.next_review)}`}
        </p>
      </div>
      <div className="flex items-center gap-3">
        <Sparkline scores={skill.history} />
        <span className="w-12 text-right text-sm font-semibold tabular-nums text-slate-900">{skill.mastery.toFixed(2)}</span>
      </div>
    </li>
  );
}

function LevelBadge({ level }: { level: MasteryLevel }) {
  return <span className={`rounded-md px-2 py-0.5 text-xs font-medium ring-1 ${LEVELS[level].badge}`}>{LEVELS[level].label}</span>;
}

function MasteryBar({ label, mastery, level }: { label: string; mastery: number; level: MasteryLevel }) {
  return (
    <div>
      <div className="mb-1 flex justify-between text-sm">
        <span className="text-slate-600 capitalize">{label}</span>
        <span className="text-slate-900">
          <span className="font-medium tabular-nums">{mastery.toFixed(2)}</span>{" "}
          <span className="text-xs text-slate-500">{LEVELS[level].label.toLowerCase()}</span>
        </span>
      </div>
      <div className="h-2 rounded-full bg-slate-100">
        <div className={`h-2 rounded-full ${LEVELS[level].bar}`} style={{ width: `${(mastery / 5) * 100}%` }} />
      </div>
    </div>
  );
}

/** Scores of one skill over time (1-5), oldest left. The exact values are in the tooltip. */
function Sparkline({ scores }: { scores: number[] }) {
  const w = 72;
  const h = 24;
  const x = (i: number) => (scores.length === 1 ? w / 2 : 3 + (i * (w - 6)) / (scores.length - 1));
  const y = (s: number) => 3 + ((5 - s) * (h - 6)) / 4;
  const label = `Scores, oldest first: ${scores.join(", ")}`;
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={label} className="shrink-0">
      <title>{label}</title>
      <line x1={0} x2={w} y1={y(3.5)} y2={y(3.5)} className="stroke-slate-200" strokeDasharray="2 2" />
      {scores.length > 1 && (
        <path
          d={scores.map((s, i) => `${i ? "L" : "M"}${x(i)},${y(s)}`).join(" ")}
          className="fill-none stroke-indigo-500"
          strokeWidth={2}
          strokeLinejoin="round"
        />
      )}
      <circle cx={x(scores.length - 1)} cy={y(scores[scores.length - 1])} r={3} className="fill-indigo-600 stroke-white" strokeWidth={1.5} />
    </svg>
  );
}

