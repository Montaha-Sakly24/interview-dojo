"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button, Card, ErrorBox, Spinner } from "@/components/ui";
import { api, json } from "@/lib/api";
import { formatDate } from "@/lib/format";
import type { InterviewPreset, SkillLevel, SkillMatch, SkillMatchItem } from "@/lib/types";

import { LevelBadge, MatchScore } from "../match-ui";

const ORDER: SkillLevel[] = ["missing", "partial", "basic", "strong"];

export function MatchView() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [match, setMatch] = useState<SkillMatch | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    api<SkillMatch>(`/matches/${id}`)
      .then(setMatch)
      .catch((e) => setError(e.message));
  }, [id]);

  async function refresh() {
    if (!match) return;
    setRefreshing(true);
    setError(null);
    try {
      const fresh = await api<SkillMatch>(
        "/matches",
        json({ document_id: match.document_id, job_offer_id: match.job_offer_id, language: match.language }),
      );
      router.replace(`/matches/${fresh.id}`); // analyzing again replaces the match
    } catch (e) {
      setError((e as Error).message);
      setRefreshing(false);
    }
  }

  function practice() {
    if (!match) return;
    const preset: InterviewPreset = {
      documentId: match.document_id,
      jobOfferId: match.job_offer_id,
      focusTopics: match.focus_topics,
      language: match.language,
    };
    sessionStorage.setItem("dojo:interview-preset", JSON.stringify(preset));
    router.push("/interviews/new");
  }

  if (!match) return error ? <ErrorBox error={error} /> : <Spinner className="size-6 text-slate-400" />;

  const required = match.skills.filter((s) => s.importance === "required");
  const niceToHave = match.skills.filter((s) => s.importance === "nice_to_have");
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <Link href="/matches" className="text-sm text-indigo-600 hover:underline">
          ← All matches
        </Link>
        <h1 className="mt-1 text-2xl font-semibold">{match.job_title}</h1>
        <p className="text-sm text-slate-500">
          {match.document_name} · analyzed {formatDate(match.updated_at)}
        </p>
      </div>

      {match.stale && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-800 ring-1 ring-amber-200">
          Your CV or this offer was analyzed again since this match.
          <Button variant="secondary" onClick={refresh} loading={refreshing}>
            Update the match
          </Button>
        </div>
      )}
      <ErrorBox error={error} />

      <Card className="flex flex-col gap-5 sm:flex-row sm:items-center">
        <div className="flex items-center gap-4 sm:flex-col sm:pr-6 sm:border-r sm:border-slate-200">
          <MatchScore score={match.score} />
          <p className="text-sm text-slate-500 sm:text-center">
            <span className="font-medium text-slate-900">
              {match.required_covered}/{match.required_total}
            </span>{" "}
            required skills
          </p>
        </div>
        <div className="flex-1 space-y-3">
          <h2 className="font-semibold">Career Advisor</h2>
          <p className="text-slate-700">{match.summary}</p>
          {!match.stale && (
            <Button variant="secondary" onClick={refresh} loading={refreshing}>
              Analyze again
            </Button>
          )}
        </div>
      </Card>

      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold">Skills the offer asks for</h2>
          <div className="flex flex-wrap gap-1.5">
            {ORDER.map((level) => (
              <LevelBadge key={level} level={level} />
            ))}
          </div>
        </div>
        <SkillList title="Required" skills={required} />
        {niceToHave.length > 0 && <SkillList title="Nice to have" skills={niceToHave} />}
        <p className="mt-3 text-xs text-slate-400">
          Levels are computed from your analyzed CV, not by the AI. Hover a level to see what it means.
        </p>
      </Card>

      {match.recommendations.length > 0 && (
        <Card>
          <h2 className="mb-3 font-semibold">Preparation plan</h2>
          <ol className="space-y-3">
            {match.recommendations.map((r, i) => (
              <li key={`${r.skill}-${i}`} className="flex gap-3 text-sm">
                <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-indigo-50 text-xs font-semibold text-indigo-700">
                  {i + 1}
                </span>
                <span>
                  <span className="font-medium text-slate-900">{r.skill}</span>
                  <span className="text-slate-600"> · {r.action}</span>
                </span>
              </li>
            ))}
          </ol>
        </Card>
      )}

      {match.focus_topics.length > 0 && (
        <Card className="space-y-3">
          <h2 className="font-semibold">Practice next</h2>
          <div className="flex flex-wrap gap-2">
            {match.focus_topics.map((t) => (
              <span key={t} className="rounded-full bg-indigo-50 px-3 py-1 text-sm text-indigo-700">
                {t}
              </span>
            ))}
          </div>
          <Button onClick={practice}>Practice these topics</Button>
        </Card>
      )}
    </div>
  );
}

function SkillList({ title, skills }: { title: string; skills: SkillMatchItem[] }) {
  const sorted = [...skills].sort((a, b) => ORDER.indexOf(a.level) - ORDER.indexOf(b.level));
  return (
    <div className="mt-2">
      <p className="text-xs font-medium tracking-wide text-slate-500 uppercase">{title}</p>
      <ul className="divide-y divide-slate-100">
        {sorted.map((s) => (
          <li key={s.skill} className="flex items-start justify-between gap-4 py-2.5 text-sm">
            <span>
              <span className="text-slate-900">{s.skill}</span>
              {(s.matched_with || s.evidence) && (
                <span className="block text-xs text-slate-500">
                  {s.matched_with && s.matched_with.toLowerCase() !== s.skill.toLowerCase() && <>via {s.matched_with}</>}
                  {s.matched_with && s.evidence && s.matched_with.toLowerCase() !== s.skill.toLowerCase() && " · "}
                  {s.evidence && <>used in “{s.evidence}”</>}
                </span>
              )}
            </span>
            <LevelBadge level={s.level} />
          </li>
        ))}
      </ul>
    </div>
  );
}
