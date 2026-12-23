"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { Button, ButtonLink, ErrorBox, ScoreBadge, Spinner, StatusBadge } from "@/components/ui";
import { ApiError, api, json } from "@/lib/api";
import { DIFFICULTY_LABELS, LANGUAGE_LABELS, MODE_LABELS, TYPE_LABELS } from "@/lib/format";
import { CRITERIA, type Interview, type Transcription, type Turn } from "@/lib/types";
import { MAX_RECORDING_SECONDS, formatSeconds, useRecorder, useSpeech, useVoicePreference } from "@/lib/voice";

const MAX_FEEDBACK_CHECKS = 30; // every 4 s: two minutes

export function InterviewView() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [interview, setInterview] = useState<Interview | null>(null);
  const [answer, setAnswer] = useState("");
  const [pendingAnswer, setPendingAnswer] = useState<string | null>(null); // shown while agents work
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"report" | "cancel" | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const [voiceOn, setVoiceOn] = useVoicePreference();
  const speech = useSpeech(interview?.language ?? "en");
  const recorder = useRecorder();
  const [transcribing, setTranscribing] = useState(false);
  const spoken = useRef<number | null>(null); // position of the last question read aloud
  const limit = useRef<ReturnType<typeof setTimeout> | null>(null); // stops a recording at 5 minutes

  useEffect(() => {
    api<Interview>(`/interviews/${id}`)
      .then(setInterview)
      .catch((e) => setError(e.message));
  }, [id]);

  // Keep the latest message in view.
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [interview?.turns.length, pendingAnswer]);

  // Modes without live feedback: the Coach may still be writing the last ones when the
  // interview ends. Look again until they are all there (a few times: it can fail).
  const [feedbackChecks, setFeedbackChecks] = useState(0);
  const feedbackPending =
    interview?.status === "completed" &&
    feedbackChecks < MAX_FEEDBACK_CHECKS &&
    interview.turns.some((t) => t.evaluation && !t.feedback);
  useEffect(() => {
    if (!feedbackPending) return;
    const timer = setTimeout(async () => {
      const latest = await api<Interview>(`/interviews/${id}`).catch(() => null);
      if (latest) setInterview(latest);
      setFeedbackChecks((n) => n + 1);
    }, 4000);
    return () => clearTimeout(timer);
  }, [feedbackPending, feedbackChecks, id]);

  // Voice mode: read each new question aloud (after the feedback, in practice mode).
  useEffect(() => {
    const question = interview?.current_question;
    if (!voiceOn || !question || pendingAnswer || spoken.current === question.position) return;
    spoken.current = question.position;
    const previous = interview.turns.filter((t) => t.answer !== null).at(-1);
    const feedback = interview.mode === "practice" ? previous?.feedback?.feedback : undefined;
    speech.speak(feedback ? `${feedback} ${question.question}` : question.question);
  }, [interview, pendingAnswer, voiceOn, speech]);

  const finishRecording = useCallback(async () => {
    if (limit.current) clearTimeout(limit.current);
    const blob = await recorder.stop();
    if (!blob.size) return;
    setTranscribing(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("audio", blob, blob.type.includes("mp4") ? "answer.mp4" : "answer.webm");
      const result = await api<Transcription>(`/interviews/${id}/transcribe`, { method: "POST", body: form });
      // Added to what is already in the box: the candidate can record in several parts.
      setAnswer((prev) => (prev.trim() ? `${prev.trim()} ${result.text}` : result.text));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setTranscribing(false);
    }
  }, [id, recorder]);

  async function startRecording() {
    speech.stop();
    setError(null);
    try {
      await recorder.start();
      // The API refuses answers longer than 5 minutes: stop just before.
      limit.current = setTimeout(finishRecording, MAX_RECORDING_SECONDS * 1000);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const submit = useCallback(async (force = false) => {
    const question = interview?.current_question;
    // When the timer runs out, send what was typed, even nothing.
    const text = answer.trim() || (force ? "(No answer: time ran out.)" : "");
    if (!question || !text || pendingAnswer) return;
    setPendingAnswer(text);
    setAnswer("");
    setError(null);
    try {
      // `position` makes a double submit harmless: the API answers 409 for a stale question.
      setInterview(await api<Interview>(`/interviews/${id}/answers`, json({ position: question.position, answer: text })));
    } catch (e) {
      setAnswer(text); // give the text back so nothing typed is lost
      setError((e as Error).message);
      if (e instanceof ApiError && e.status === 409) {
        setInterview(await api<Interview>(`/interviews/${id}`));
      }
    } finally {
      setPendingAnswer(null);
    }
  }, [answer, id, interview, pendingAnswer]);

  async function generateReport() {
    setBusy("report");
    setError(null);
    try {
      await api(`/interviews/${id}/report`, { method: "POST" });
      router.push(`/interviews/${id}/report`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(null);
    }
  }

  async function cancel() {
    if (!confirm("Stop this interview? It can't be resumed.")) return;
    setBusy("cancel");
    try {
      setInterview(await api<Interview>(`/interviews/${id}/cancel`, { method: "POST" }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  if (!interview) return error ? <ErrorBox error={error} /> : <Spinner className="size-6 text-slate-400" />;

  const current = interview.current_question;
  const answered = interview.turns.filter((t) => t.answer !== null);
  const liveFeedback = interview.mode === "practice";

  return (
    <div className="mx-auto max-w-3xl">
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold">Interview</h1>
            <StatusBadge status={interview.status} />
          </div>
          <p className="mt-1 text-xs text-slate-500">
            {[
              TYPE_LABELS[interview.interview_type],
              DIFFICULTY_LABELS[interview.difficulty],
              MODE_LABELS[interview.mode],
              LANGUAGE_LABELS[interview.language],
            ].join(" · ")}
          </p>
          <TopicProgress interview={interview} />
        </div>
        {interview.status === "in_progress" && (
          <div className="flex gap-2">
            {speech.supported && recorder.supported && (
              <Button
                variant="secondary"
                aria-pressed={voiceOn}
                onClick={() => {
                  if (voiceOn) speech.stop();
                  else spoken.current = null; // read the current question now
                  setVoiceOn(!voiceOn);
                }}
              >
                {voiceOn ? "🔊 Voice on" : "🔈 Voice off"}
              </Button>
            )}
            {recorder.supported && (
              <ButtonLink href={`/interviews/${id}/room`} variant="secondary">
                🎥 Video room
              </ButtonLink>
            )}
            <Button variant="secondary" onClick={cancel} loading={busy === "cancel"} disabled={!!pendingAnswer}>
              Stop interview
            </Button>
          </div>
        )}
      </div>

      <ol className="space-y-6">
        {interview.turns.map((turn) => (
          <TurnBlock
            key={turn.position}
            turn={turn}
            feedbackPending={feedbackPending}
            // current_question is a copy of the last turn in the JSON: compare positions, not objects.
            pendingAnswer={turn.position === current?.position ? pendingAnswer : null}
            liveFeedback={liveFeedback}
            onSpeak={speech.supported ? () => speech.speak(turn.question) : undefined}
          />
        ))}
      </ol>

      <div ref={bottom} className="mt-6 space-y-4">
        <ErrorBox error={error} />

        {!liveFeedback && interview.status === "in_progress" && (
          <p className="text-xs text-slate-500">
            {MODE_LABELS[interview.mode]} mode: scores and coaching are revealed when the interview ends.
          </p>
        )}

        {current && !pendingAnswer && (
          <div className="rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
            {interview.answer_time_limit && (
              <Countdown
                key={current.position}
                seconds={interview.answer_time_limit}
                onExpire={() => submit(true)}
              />
            )}
            <textarea
              value={answer}
              onChange={(e) => setAnswer(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) submit();
              }}
              rows={5}
              maxLength={5000}
              autoFocus
              placeholder={
                recorder.supported
                  ? "Type your answer, or record it with the microphone…"
                  : "Type your answer as you would say it in the interview…"
              }
              className="block w-full resize-y border-0 p-0 text-slate-900 placeholder:text-slate-400 focus:ring-0 focus:outline-none"
            />
            {recorder.state === "recording" && (
              <p className="mt-2 flex items-center gap-2 text-sm text-rose-700" role="status">
                <span className="size-2.5 animate-pulse rounded-full bg-rose-600" />
                Recording {formatSeconds(recorder.seconds)} / {formatSeconds(MAX_RECORDING_SECONDS)}: answer
                out loud, then press Stop.
              </p>
            )}
            {transcribing && (
              <p className="mt-2 flex items-center gap-2 text-sm text-slate-500" role="status">
                <Spinner /> Transcribing your answer…
              </p>
            )}
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs text-slate-400">
                {answer.length}/5000 · Ctrl+Enter to send
                {recorder.supported && " · check the transcription before sending"}
              </span>
              <div className="flex gap-2">
                {recorder.supported &&
                  (recorder.state === "recording" ? (
                    <Button variant="secondary" onClick={finishRecording}>
                      ■ Stop
                    </Button>
                  ) : (
                    <Button variant="secondary" onClick={startRecording} loading={transcribing}>
                      🎤 {answer.trim() ? "Record more" : "Record answer"}
                    </Button>
                  ))}
                <Button
                  onClick={() => submit()}
                  disabled={!answer.trim() || recorder.state === "recording" || transcribing}
                >
                  Send answer
                </Button>
              </div>
            </div>
          </div>
        )}

        {interview.status === "completed" && (
          <div className="rounded-xl bg-emerald-50 p-5 ring-1 ring-emerald-200">
            <p className="font-medium text-emerald-900">Interview complete: {answered.length} answers.</p>
            <p className="mt-1 text-sm text-emerald-800">
              The Coach can now write your final report with scores per criterion and per topic.
            </p>
            <div className="mt-4 flex gap-2">
              <Button onClick={generateReport} loading={busy === "report"}>
                {busy === "report" ? "Writing your report…" : "Generate my report"}
              </Button>
              <ButtonLink href={`/interviews/${id}/report`} variant="secondary">
                View existing report
              </ButtonLink>
            </div>
          </div>
        )}

        {interview.status === "cancelled" && (
          <p className="text-sm text-slate-500">
            This interview was stopped. <Link href="/interviews/new" className="text-indigo-600 hover:underline">Start a new one</Link>.
          </p>
        )}
      </div>
    </div>
  );
}

function TopicProgress({ interview }: { interview: Interview }) {
  const covered = new Set(interview.turns.filter((t) => t.answer !== null).map((t) => t.topic));
  const currentTopic = interview.current_question?.topic;
  return (
    <ol className="mt-3 flex flex-wrap gap-1.5">
      {interview.topics.map((topic, i) => {
        const state = topic === currentTopic ? "current" : covered.has(topic) ? "done" : "todo";
        const style = {
          current: "bg-indigo-600 text-white",
          done: "bg-indigo-50 text-indigo-700",
          todo: "bg-slate-100 text-slate-500",
        }[state];
        return (
          <li key={topic} className={`rounded-full px-2.5 py-0.5 text-xs ${style}`} title={topic}>
            {i + 1}. {topic.length > 40 ? topic.slice(0, 40) + "…" : topic}
          </li>
        );
      })}
    </ol>
  );
}

function TurnBlock({
  turn,
  pendingAnswer,
  liveFeedback,
  feedbackPending,
  onSpeak,
}: {
  turn: Turn;
  pendingAnswer: string | null;
  liveFeedback: boolean;
  feedbackPending: boolean;
  onSpeak?: () => void;
}) {
  const answer = turn.answer ?? pendingAnswer;
  return (
    <li className="space-y-3">
      {/* Interviewer */}
      <div className="flex gap-3">
        <Avatar label="AI" className="bg-indigo-600 text-white" />
        <div className="max-w-[85%] rounded-2xl rounded-tl-sm bg-white px-4 py-3 shadow-sm ring-1 ring-slate-200">
          <p className="mb-1 text-xs text-slate-400">
            Interviewer · {turn.topic}
            {turn.is_follow_up && <span className="ml-1 rounded bg-amber-50 px-1.5 text-amber-700">follow-up</span>}
            {onSpeak && (
              <button
                onClick={onSpeak}
                className="ml-2 text-slate-400 hover:text-indigo-600"
                aria-label="Read the question aloud"
                title="Read aloud"
              >
                🔊
              </button>
            )}
          </p>
          <p className="whitespace-pre-line text-slate-800">{turn.question}</p>
          {turn.skills?.length > 0 && (
            <p className="mt-2 flex flex-wrap gap-1">
              {turn.skills.map((s) => (
                <span key={s} className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-500">
                  {s}
                </span>
              ))}
            </p>
          )}
        </div>
      </div>

      {/* Candidate */}
      {answer && (
        <div className="flex flex-row-reverse gap-3">
          <Avatar label="You" className="bg-slate-200 text-slate-700" />
          <div className="max-w-[85%] rounded-2xl rounded-tr-sm bg-indigo-600 px-4 py-3 text-white">
            <p className="whitespace-pre-line">{answer}</p>
          </div>
        </div>
      )}

      {pendingAnswer && (
        <p className="flex items-center gap-2 pl-11 text-sm text-slate-500">
          <Spinner />
          {liveFeedback
            ? "The Evaluator is scoring your answer and the Coach is writing feedback…"
            : "The Interviewer is preparing the next question…"}
        </p>
      )}

      {/* Evaluator + Coach */}
      {turn.evaluation && (
        <div className="ml-11 rounded-xl bg-slate-100/70 p-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <ScoreBadge score={turn.evaluation.overall} label="Overall" />
            {CRITERIA.map((c) => (
              <span key={c} className="text-xs text-slate-500">
                <span className="capitalize">{c}</span> <span className="font-medium text-slate-700">{turn.evaluation!.scores[c]}</span>
              </span>
            ))}
          </div>
          {turn.feedback && <p className="mt-3 text-slate-700">{turn.feedback.feedback}</p>}
          {!turn.feedback && feedbackPending && (
            <p className="mt-3 flex items-center gap-2 text-slate-500" role="status">
              <Spinner /> The Coach is writing feedback on this answer…
            </p>
          )}
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <NoteList title="Strengths" items={turn.evaluation.strengths} tone="text-emerald-700" />
            <NoteList title="To improve" items={turn.evaluation.weaknesses} tone="text-rose-700" />
          </div>
          {turn.feedback && turn.feedback.tips.length > 0 && (
            <NoteList title="Coach tips" items={turn.feedback.tips} tone="text-indigo-700" className="mt-3" />
          )}
        </div>
      )}
    </li>
  );
}

function NoteList({ title, items, tone, className = "" }: { title: string; items: string[]; tone: string; className?: string }) {
  if (!items.length) return null;
  return (
    <div className={className}>
      <p className={`mb-1 text-xs font-semibold ${tone}`}>{title}</p>
      <ul className="list-disc space-y-0.5 pl-4 text-slate-600">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

function Avatar({ label, className }: { label: string; className: string }) {
  return (
    <span className={`flex size-8 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold ${className}`}>
      {label}
    </span>
  );
}

/** Counts down the time left for the current answer; calls onExpire once at zero. */
function Countdown({ seconds, onExpire }: { seconds: number; onExpire: () => void }) {
  const [left, setLeft] = useState(seconds);
  const expire = useRef(onExpire);
  useEffect(() => {
    expire.current = onExpire;
  });

  useEffect(() => {
    const end = Date.now() + seconds * 1000;
    const timer = setInterval(() => {
      const remaining = Math.max(0, Math.round((end - Date.now()) / 1000));
      setLeft(remaining);
      if (remaining === 0) {
        clearInterval(timer);
        expire.current();
      }
    }, 250);
    return () => clearInterval(timer);
  }, [seconds]);

  const urgent = left <= 30;
  const minutes = Math.floor(left / 60);
  const secs = String(left % 60).padStart(2, "0");
  return (
    <div className="mb-3">
      <div className="mb-1 flex justify-between text-xs">
        <span className="text-slate-500">Time left for this answer</span>
        <span role="timer" aria-live={urgent ? "assertive" : "off"} className={`font-semibold tabular-nums ${urgent ? "text-rose-600" : "text-slate-700"}`}>
          {minutes}:{secs}
        </span>
      </div>
      <div className="h-1.5 rounded-full bg-slate-100">
        <div
          className={`h-1.5 rounded-full transition-[width] duration-300 ${urgent ? "bg-rose-500" : "bg-indigo-500"}`}
          style={{ width: `${(left / seconds) * 100}%` }}
        />
      </div>
    </div>
  );
}
