"use client";

// The video interview room: a stylized AI recruiter, your camera, captions, and a
// hands-free loop. The recruiter speaks; recording starts by itself; it stops after
// a silence; the transcript is shown for a few seconds (to fix a misheard word) and
// sent; the agents answer; repeat.
//
// Privacy: the camera is only shown to you. The video never leaves the browser
// (the optional self-recording is a local download); only the audio of each answer
// is sent, to be transcribed, and it is not stored.

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { type AvatarState, RecruiterAvatar } from "@/components/recruiter-avatar";
import { Button, ErrorBox, ScoreBadge, Spinner } from "@/components/ui";
import { ApiError, api, json } from "@/lib/api";
import type { Interview, Transcription, Turn, TurnDelivery } from "@/lib/types";
import { MAX_RECORDING_SECONDS, formatSeconds, openMicrophone, useRecorder, useSpeech } from "@/lib/voice";

type Phase = "setup" | "asking" | "listening" | "transcribing" | "review" | "thinking" | "done";

const AUTO_SEND_SECONDS = 8;
const SILENCE_MS = 2500;

const CLOSING = {
  en: "Thank you, that's the end of the interview. You can now generate your report.",
  fr: "Merci, l'entretien est terminé. Vous pouvez maintenant générer votre rapport.",
};

export function RoomView() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [interview, setInterview] = useState<Interview | null>(null);
  const [phase, setPhase] = useState<Phase>("setup");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [delivery, setDelivery] = useState<TurnDelivery | null>(null);
  const [editing, setEditing] = useState(false);
  const [countdown, setCountdown] = useState(AUTO_SEND_SECONDS);
  const [recordSelf, setRecordSelf] = useState(false);
  const [selfRecording, setSelfRecording] = useState<string | null>(null); // blob URL
  const [hasCamera, setHasCamera] = useState(false);
  const [recordingSelf, setRecordingSelf] = useState(false);

  const speech = useSpeech(interview?.language ?? "en");
  const recorder = useRecorder();
  const stream = useRef<MediaStream | null>(null);
  const video = useRef<HTMLVideoElement>(null);
  const selfRecorder = useRef<MediaRecorder | null>(null);
  const selfChunks = useRef<Blob[]>([]);
  const limit = useRef<ReturnType<typeof setTimeout> | null>(null);
  const live = useRef(true); // false once the user leaves the room

  useEffect(() => {
    api<Interview>(`/interviews/${id}`)
      .then(setInterview)
      .catch((e) => setError(e.message));
  }, [id]);

  // Leaving the page: stop the camera, the microphone and the voice.
  useEffect(() => {
    live.current = true; // (React may mount, unmount and mount again in development)
    return () => {
      live.current = false;
      if (limit.current) clearTimeout(limit.current);
      if (selfRecorder.current?.state === "recording") selfRecorder.current.stop();
      stream.current?.getTracks().forEach((t) => t.stop());
      window.speechSynthesis?.cancel();
    };
  }, []);

  const stopSelfRecording = useCallback(() => {
    const rec = selfRecorder.current;
    if (!rec || rec.state !== "recording") return;
    rec.onstop = () => setSelfRecording(URL.createObjectURL(new Blob(selfChunks.current, { type: rec.mimeType })));
    rec.stop();
    setRecordingSelf(false);
  }, []);

  // --- the loop ---------------------------------------------------------

  const finishListening = useCallback(async () => {
    if (limit.current) clearTimeout(limit.current);
    const blob = await recorder.stop();
    if (!live.current) return;
    if (!blob.size) {
      setPhase("review");
      return;
    }
    setPhase("transcribing");
    try {
      const form = new FormData();
      form.append("audio", blob, blob.type.includes("mp4") ? "answer.mp4" : "answer.webm");
      // replace=true: a new take of this answer replaces the previous one.
      const result = await api<Transcription>(`/interviews/${id}/transcribe?replace=true`, { method: "POST", body: form });
      setDraft(result.text);
      setDelivery(result.delivery);
      setCountdown(AUTO_SEND_SECONDS);
      setEditing(false);
    } catch (e) {
      setDraft("");
      setError((e as Error).message);
    }
    setPhase("review");
  }, [id, recorder]);

  const listen = useCallback(
    async (timeLimit: number | null) => {
      if (!live.current || !stream.current) return;
      setError(null);
      setDraft("");
      setDelivery(null);
      setPhase("listening");
      await recorder.start({ stream: stream.current, onSilence: finishListening, silenceMs: SILENCE_MS });
      const seconds = Math.min(timeLimit ?? MAX_RECORDING_SECONDS, MAX_RECORDING_SECONDS);
      limit.current = setTimeout(finishListening, seconds * 1000);
    },
    [finishListening, recorder],
  );

  const ask = useCallback(
    async (current: Interview, feedback?: string) => {
      const question = current.current_question;
      if (!question) return;
      setPhase("asking");
      await speech.speak(feedback ? `${feedback} ${question.question}` : question.question);
      await listen(current.answer_time_limit);
    },
    [listen, speech],
  );

  const send = useCallback(async () => {
    const question = interview?.current_question;
    const text = draft.trim();
    if (!interview || !question || !text) return;
    setPhase("thinking");
    setError(null);
    try {
      const next = await api<Interview>(`/interviews/${id}/answers`, json({ position: question.position, answer: text }));
      if (!live.current) return;
      setInterview(next);
      setDraft("");
      if (next.status !== "in_progress") {
        setPhase("done");
        stopSelfRecording();
        await speech.speak(CLOSING[next.language]);
        return;
      }
      const answered = next.turns.find((t) => t.position === question.position);
      const feedback = next.mode === "practice" ? answered?.feedback?.feedback : undefined;
      await ask(next, feedback);
    } catch (e) {
      setError((e as Error).message);
      setPhase("review");
      if (e instanceof ApiError && e.status === 409) setInterview(await api<Interview>(`/interviews/${id}`));
    }
  }, [ask, draft, id, interview, speech, stopSelfRecording]);

  // Review: the transcript is sent after a few seconds, unless the candidate edits it.
  useEffect(() => {
    if (phase !== "review" || editing || !draft.trim()) return;
    const timer = setTimeout(() => (countdown <= 1 ? send() : setCountdown((c) => c - 1)), 1000);
    return () => clearTimeout(timer);
  }, [phase, editing, draft, countdown, send]);

  async function join() {
    if (!interview) return;
    setError(null);
    try {
      try {
        stream.current = await openMicrophone(true);
        setHasCamera(true);
      } catch {
        // No camera (or refused): the interview still works with the microphone only.
        stream.current = await openMicrophone(false);
        setNotice("No camera: the interview continues with your microphone only.");
      }
    } catch (e) {
      setError((e as Error).message);
      return;
    }
    if (recordSelf) {
      selfChunks.current = [];
      const rec = new MediaRecorder(stream.current);
      rec.ondataavailable = (e) => e.data.size && selfChunks.current.push(e.data);
      rec.start(1000);
      selfRecorder.current = rec;
      setRecordingSelf(true);
    }
    await ask(interview);
  }

  // Show the camera once the stream exists.
  useEffect(() => {
    if (video.current && stream.current && hasCamera) video.current.srcObject = stream.current;
  }, [hasCamera, phase]);

  function leave() {
    live.current = false;
    stopSelfRecording();
    router.push(`/interviews/${id}`);
  }

  // --- render -------------------------------------------------------------

  if (!interview) return error ? <ErrorBox error={error} /> : <Spinner className="size-6 text-slate-400" />;

  if (interview.status !== "in_progress" && phase === "setup") {
    return (
      <div className="mx-auto max-w-xl space-y-4">
        <p className="text-slate-700">This interview is {interview.status}.</p>
        <Link href={`/interviews/${id}`} className="text-indigo-600 hover:underline">
          Back to the interview
        </Link>
      </div>
    );
  }

  const question = interview.current_question;
  const answered = interview.turns.filter((t) => t.answer !== null);
  const last: Turn | undefined = answered.at(-1);
  const avatarState: AvatarState =
    phase === "asking" || (phase === "done" && speech.speaking)
      ? "speaking"
      : phase === "listening"
        ? "listening"
        : phase === "thinking" || phase === "transcribing"
          ? "thinking"
          : "idle";

  return (
    <div className="mx-auto max-w-5xl space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Video interview</h1>
          <p className="text-sm text-slate-500">
            Question {Math.min(answered.length + 1, interview.turns.length)} · topic {question?.topic ?? "—"} ·{" "}
            {interview.topics.length} topics
          </p>
        </div>
        <Button variant="secondary" onClick={leave}>
          Leave the room
        </Button>
      </div>

      <ErrorBox error={error} />
      {notice && <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">{notice}</p>}

      <div className="overflow-hidden rounded-2xl bg-slate-900 p-3 shadow-lg">
        <div className="grid gap-3 md:grid-cols-2">
          <div className="aspect-video rounded-xl bg-slate-800">
            <RecruiterAvatar state={avatarState} level={recorder.level} />
          </div>
          <div className="relative aspect-video overflow-hidden rounded-xl bg-slate-800">
            {hasCamera ? (
              <video ref={video} autoPlay muted playsInline className="size-full -scale-x-100 object-cover" aria-label="Your camera" />
            ) : (
              <div className="flex size-full items-center justify-center text-sm text-slate-400">
                {phase === "setup" ? "Your camera appears here" : "Camera off"}
              </div>
            )}
            <span className="absolute bottom-2 left-2 flex items-center gap-1.5 rounded bg-black/50 px-2 py-0.5 text-xs text-white">
              You
              {phase === "listening" && (
                <span className="flex h-3 items-end gap-px" aria-hidden>
                  {[0.3, 0.6, 1].map((t) => (
                    <span key={t} className="w-1 rounded-sm bg-emerald-400" style={{ height: `${Math.max(15, Math.min(100, recorder.level * 100 * t * 1.5))}%` }} />
                  ))}
                </span>
              )}
            </span>
            {recordingSelf && (
              <span className="absolute top-2 right-2 flex items-center gap-1 rounded bg-black/50 px-2 py-0.5 text-xs text-white">
                <span className="size-2 animate-pulse rounded-full bg-rose-500" /> Recording (on this device)
              </span>
            )}
          </div>
        </div>

        {/* captions */}
        <div className="mt-3 min-h-16 rounded-xl bg-black/40 px-4 py-3 text-center" aria-live="polite">
          {phase === "done" ? (
            <p className="text-white">{CLOSING[interview.language]}</p>
          ) : question && phase !== "setup" ? (
            <p className="text-lg text-white">{question.question}</p>
          ) : (
            <p className="text-slate-400">The recruiter will greet you with the first question.</p>
          )}
        </div>
      </div>

      {/* controls */}
      <div className="rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200">
        {phase === "setup" && (
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-2 text-sm text-slate-600">
              <p>
                The recruiter asks each question out loud. Answer when you hear it: recording starts by itself and stops after a
                short silence. You can check the transcript before it is sent.
              </p>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={recordSelf} onChange={(e) => setRecordSelf(e.target.checked)} className="rounded" />
                Record myself to watch it afterwards (the video stays on this device)
              </label>
            </div>
            <Button onClick={join}>Turn on camera and start</Button>
          </div>
        )}

        {phase === "asking" && <p className="text-sm text-slate-500">The recruiter is speaking… Get ready to answer.</p>}

        {phase === "listening" && (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="flex items-center gap-2 text-sm text-rose-700" role="status">
              <span className="size-2.5 animate-pulse rounded-full bg-rose-600" />
              Listening {formatSeconds(recorder.seconds)}: answer out loud. A silence of a few seconds ends your answer.
            </p>
            <Button onClick={finishListening}>I&apos;m done answering</Button>
          </div>
        )}

        {phase === "transcribing" && (
          <p className="flex items-center gap-2 text-sm text-slate-500" role="status">
            <Spinner /> Transcribing your answer…
          </p>
        )}

        {phase === "review" && (
          <div className="space-y-3">
            {editing ? (
              <textarea
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                rows={4}
                maxLength={5000}
                autoFocus
                className="block w-full rounded-lg border-slate-300 text-slate-900"
              />
            ) : draft ? (
              <blockquote className="rounded-lg bg-slate-50 px-4 py-3 text-slate-800">{draft}</blockquote>
            ) : (
              <p className="text-sm text-slate-500">Nothing was transcribed. Try again, closer to the microphone.</p>
            )}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs text-slate-500">
                {[delivery?.wpm && `${delivery.wpm} words/min`, draft && !editing && `Sending in ${countdown} s`]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
              <div className="flex gap-2">
                <Button variant="secondary" onClick={() => listen(interview.answer_time_limit)}>
                  Record again
                </Button>
                {draft && !editing && (
                  <Button variant="secondary" onClick={() => setEditing(true)}>
                    Edit
                  </Button>
                )}
                <Button onClick={send} disabled={!draft.trim()}>
                  Send now
                </Button>
              </div>
            </div>
          </div>
        )}

        {phase === "thinking" && (
          <p className="flex items-center gap-2 text-sm text-slate-500" role="status">
            <Spinner />
            {interview.mode === "practice"
              ? "The Evaluator is scoring your answer and the Coach is writing feedback…"
              : "The recruiter is preparing the next question…"}
          </p>
        )}

        {phase === "done" && (
          <div className="flex flex-wrap items-center gap-2">
            <Button onClick={() => router.push(`/interviews/${id}`)}>Go to the report</Button>
            {selfRecording && (
              <a href={selfRecording} download="my-interview.webm" className="text-sm text-indigo-600 hover:underline">
                Download my recording
              </a>
            )}
          </div>
        )}
      </div>

      {/* practice mode: the last answer's evaluation */}
      {interview.mode === "practice" && last?.evaluation && phase !== "setup" && (
        <div className="rounded-xl bg-slate-50 p-4 text-sm ring-1 ring-slate-200">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <span className="font-medium text-slate-900">Last answer</span>
            <ScoreBadge score={last.evaluation.overall} label="Overall" />
            {last.delivery?.wpm && <span className="text-xs text-slate-500">{last.delivery.wpm} words/min</span>}
          </div>
          {last.feedback && (
            <>
              <p className="text-slate-700">{last.feedback.feedback}</p>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-slate-600">
                {last.feedback.tips.map((tip) => (
                  <li key={tip}>{tip}</li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
    </div>
  );
}
