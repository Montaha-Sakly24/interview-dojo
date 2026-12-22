"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button, Card, ErrorBox, PageHeader, Spinner } from "@/components/ui";
import { api, json } from "@/lib/api";
import { DIFFICULTY_LABELS, LANGUAGE_LABELS, MODE_LABELS, TYPE_LABELS } from "@/lib/format";
import { setVoicePreference, useVoicePreference } from "@/lib/voice";
import type {
  Difficulty,
  Document,
  Interview,
  InterviewMode,
  InterviewPreset,
  InterviewType,
  JobOffer,
  Language,
  Page,
  RoleTemplate,
} from "@/lib/types";

const selectClass =
  "mt-1 block w-full rounded-lg border-0 bg-white px-3 py-2 text-slate-900 ring-1 ring-slate-300 focus:ring-2 focus:ring-indigo-500 focus:outline-none";

const TYPE_HINTS: Record<InterviewType, string> = {
  mixed: "Technical topics plus one behavioral topic.",
  technical: "Concepts, design choices and hands-on experience.",
  behavioral: "Past situations, answered with the STAR method.",
  hr: "Motivation, career goals, strengths and weaknesses.",
  situational: "“What would you do if…” scenarios.",
};

const ANSWER_FORMATS = { text: "Typed", voice: "Voice", video: "Video" } as const;
const ANSWER_FORMAT_HINTS = {
  text: "You type your answers.",
  video:
    "A video-call room: the AI recruiter asks out loud, you answer to your camera, hands-free. Your video stays in your browser; only the audio of each answer is transcribed (not stored).",
  voice: "Questions are read aloud and you answer with your microphone. Your answer is transcribed (Whisper, on the server) and you can correct it before sending. The audio is not stored.",
};

const MODE_HINTS: Record<InterviewMode, string> = {
  practice: "Scores and coaching after every answer.",
  realistic: "No feedback until the end, like a real interview.",
  timed: "Realistic, with a countdown for each answer.",
};

/** A skill match can open this form with its CV, offer and topics already chosen (one use only). */
function takePreset(): InterviewPreset | null {
  const raw = sessionStorage.getItem("dojo:interview-preset");
  sessionStorage.removeItem("dojo:interview-preset");
  return raw ? (JSON.parse(raw) as InterviewPreset) : null;
}

type Target = { kind: "offer"; id: string } | { kind: "template"; id: string } | { kind: "general" };

export default function NewInterviewPage() {
  const router = useRouter();
  const [docs, setDocs] = useState<Document[] | null>(null);
  const [offers, setOffers] = useState<JobOffer[] | null>(null);
  const [templates, setTemplates] = useState<RoleTemplate[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  const [documentId, setDocumentId] = useState("");
  const [target, setTarget] = useState<Target>({ kind: "general" });
  const [type, setType] = useState<InterviewType>("mixed");
  const [difficulty, setDifficulty] = useState<Difficulty>("intermediate");
  const [language, setLanguage] = useState<Language>("en");
  const [mode, setMode] = useState<InterviewMode>("practice");
  const [voicePreferred] = useVoicePreference();
  const [answerFormat, setAnswerFormat] = useState<keyof typeof ANSWER_FORMATS | null>(null);
  const format = answerFormat ?? (voicePreferred ? "voice" : "text"); // last choice on this device
  const [timeLimit, setTimeLimit] = useState(180);
  const [maxTopics, setMaxTopics] = useState(3);
  const [topicInput, setTopicInput] = useState("");
  const [focusTopics, setFocusTopics] = useState<string[]>([]);

  useEffect(() => {
    Promise.all([
      api<Page<Document>>("/documents?limit=50"),
      api<Page<JobOffer>>("/job-offers?limit=50"),
      api<RoleTemplate[]>("/interviews/templates"),
    ])
      .then(([d, o, t]) => {
        // Only analyzed inputs can drive an interview.
        const analyzedDocs = d.items.filter((doc) => doc.profile);
        const analyzedOffers = o.items.filter((offer) => offer.requirements);
        setDocs(analyzedDocs);
        setOffers(analyzedOffers);
        setTemplates(t);
        if (analyzedDocs[0]) setDocumentId(analyzedDocs[0].id);
        if (analyzedOffers[0]) setTarget({ kind: "offer", id: analyzedOffers[0].id });
        const preset = takePreset();
        if (preset?.documentId && analyzedDocs.some((doc) => doc.id === preset.documentId)) {
          setDocumentId(preset.documentId);
        }
        if (preset?.jobOfferId && analyzedOffers.some((offer) => offer.id === preset.jobOfferId)) {
          setTarget({ kind: "offer", id: preset.jobOfferId });
        }
        if (preset?.language) setLanguage(preset.language);
        if (preset?.difficulty) setDifficulty(preset.difficulty);
        const topics = (preset?.focusTopics ?? []).slice(0, 8);
        if (topics.length) {
          setFocusTopics(topics);
          setMaxTopics((n) => Math.max(n, topics.length));
        }
      })
      .catch((e) => setError(e.message));
  }, []);

  function addTopic() {
    const topic = topicInput.trim();
    if (!topic || focusTopics.some((t) => t.toLowerCase() === topic.toLowerCase())) return;
    const next = [...focusTopics, topic].slice(0, 8);
    setFocusTopics(next);
    setMaxTopics((n) => Math.max(n, next.length));
    setTopicInput("");
  }

  async function start(event: React.FormEvent) {
    event.preventDefault();
    setStarting(true);
    setError(null);
    try {
      const interview = await api<Interview>(
        "/interviews",
        json({
          document_id: documentId || null,
          job_offer_id: target.kind === "offer" ? target.id : null,
          template: target.kind === "template" ? target.id : null,
          max_topics: maxTopics,
          interview_type: type,
          difficulty,
          language,
          mode,
          answer_time_limit: mode === "timed" ? timeLimit : null,
          focus_topics: focusTopics,
        }),
      );
      setVoicePreference(format === "voice");
      router.push(format === "video" ? `/interviews/${interview.id}/room` : `/interviews/${interview.id}`);
    } catch (e) {
      setError((e as Error).message);
      setStarting(false);
    }
  }

  if (!docs || !offers || !templates) {
    return error ? <ErrorBox error={error} /> : <Spinner className="size-6 text-slate-400" />;
  }

  const targetValue = target.kind === "general" ? "general" : `${target.kind}:${target.id}`;

  return (
    <>
      <PageHeader title="New interview" subtitle="Choose what to practice and how the interview should run." />
      <form onSubmit={start} className="grid gap-6 lg:grid-cols-2">
        <Card className="space-y-5">
          <h2 className="font-semibold">What to practice for</h2>
          <label className="block">
            <span className="text-sm font-medium text-slate-700">Your CV</span>
            <select value={documentId} onChange={(e) => setDocumentId(e.target.value)} className={selectClass}>
              <option value="">No CV (general questions)</option>
              {docs.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.filename}
                </option>
              ))}
            </select>
            {docs.length === 0 && (
              <span className="mt-1 block text-xs text-slate-500">
                <Link href="/documents" className="text-indigo-600 hover:underline">
                  Upload and analyze a CV
                </Link>{" "}
                for questions about your experience.
              </span>
            )}
          </label>

          <label className="block">
            <span className="text-sm font-medium text-slate-700">Target role</span>
            <select
              value={targetValue}
              onChange={(e) => {
                const [kind, id] = e.target.value.split(":");
                setTarget(kind === "general" ? { kind: "general" } : { kind: kind as "offer" | "template", id });
              }}
              className={selectClass}
            >
              {offers.length > 0 && (
                <optgroup label="My job offers">
                  {offers.map((o) => (
                    <option key={o.id} value={`offer:${o.id}`}>
                      {o.title}
                      {o.company ? ` · ${o.company}` : ""}
                    </option>
                  ))}
                </optgroup>
              )}
              <optgroup label="Role templates">
                {templates.map((t) => (
                  <option key={t.id} value={`template:${t.id}`}>
                    {t.title}
                  </option>
                ))}
              </optgroup>
              <option value="general">No specific role (general interview)</option>
            </select>
            {target.kind === "template" && (
              <span className="mt-1 block text-xs text-slate-500">
                {templates.find((t) => t.id === target.id)?.description}
              </span>
            )}
          </label>

          <div>
            <span className="text-sm font-medium text-slate-700">Topics you want (optional)</span>
            <div className="mt-1 flex gap-2">
              <input
                value={topicInput}
                onChange={(e) => setTopicInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    addTopic();
                  }
                }}
                maxLength={80}
                placeholder="e.g. SQL joins, Docker, a team conflict…"
                className="block w-full rounded-lg border-0 px-3 py-2 text-slate-900 ring-1 ring-slate-300 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
              />
              <Button type="button" variant="secondary" onClick={addTopic} disabled={!topicInput.trim() || focusTopics.length >= 8}>
                Add
              </Button>
            </div>
            {focusTopics.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {focusTopics.map((topic) => (
                  <span key={topic} className="inline-flex items-center gap-1 rounded-md bg-indigo-50 py-0.5 pr-1 pl-2 text-xs text-indigo-700">
                    {topic}
                    <button
                      type="button"
                      aria-label={`Remove ${topic}`}
                      onClick={() => setFocusTopics(focusTopics.filter((t) => t !== topic))}
                      className="rounded px-1 hover:bg-indigo-100"
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            )}
            <span className="mt-1 block text-xs text-slate-500">They come first; the Interviewer plans the rest.</span>
          </div>

          <label className="block">
            <span className="text-sm font-medium text-slate-700">Number of topics</span>
            <select value={maxTopics} onChange={(e) => setMaxTopics(Number(e.target.value))} className={selectClass}>
              {[1, 2, 3, 4, 5, 6, 7, 8]
                .filter((n) => n >= focusTopics.length)
                .map((n) => (
                  <option key={n} value={n}>
                    {n} {n === 1 ? "topic" : "topics"}
                  </option>
                ))}
            </select>
            <span className="mt-1 block text-xs text-slate-500">A weak answer gets one follow-up question on the same topic.</span>
          </label>
        </Card>

        <Card className="space-y-5">
          <h2 className="font-semibold">How it runs</h2>

          <Choice label="Interview type" value={type} options={TYPE_LABELS} onChange={setType} hint={TYPE_HINTS[type]} />
          <Choice label="Difficulty" value={difficulty} options={DIFFICULTY_LABELS} onChange={setDifficulty} />
          <Choice label="Mode" value={mode} options={MODE_LABELS} onChange={setMode} hint={MODE_HINTS[mode]} />

          {mode === "timed" && (
            <label className="block">
              <span className="text-sm font-medium text-slate-700">Time per answer</span>
              <select value={timeLimit} onChange={(e) => setTimeLimit(Number(e.target.value))} className={selectClass}>
                {[60, 120, 180, 300].map((s) => (
                  <option key={s} value={s}>
                    {s / 60} {s === 60 ? "minute" : "minutes"}
                  </option>
                ))}
              </select>
              <span className="mt-1 block text-xs text-slate-500">When time runs out, what you typed is sent.</span>
            </label>
          )}

          <Choice label="Language" value={language} options={LANGUAGE_LABELS} onChange={setLanguage} hint="Questions, feedback and report." />
          <Choice
            label="Answers"
            value={format}
            options={ANSWER_FORMATS}
            onChange={setAnswerFormat}
            hint={ANSWER_FORMAT_HINTS[format]}
          />

          <ErrorBox error={error} />
          <Button type="submit" loading={starting} className="w-full">
            {starting ? "Planning your interview…" : format === "voice" ? "Start the voice interview" : format === "video" ? "Enter the video room" : "Start the interview"}
          </Button>
        </Card>
      </form>
    </>
  );
}

/** A row of segmented buttons: every option visible at a glance. */
function Choice<T extends string>({
  label,
  value,
  options,
  onChange,
  hint,
}: {
  label: string;
  value: T;
  options: Record<T, string>;
  onChange: (value: T) => void;
  hint?: string;
}) {
  return (
    <fieldset>
      <legend className="text-sm font-medium text-slate-700">{label}</legend>
      <div className="mt-1 flex flex-wrap gap-1.5">
        {(Object.keys(options) as T[]).map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={value === key}
            onClick={() => onChange(key)}
            className={`rounded-lg px-3 py-1.5 text-sm ring-1 transition ${
              value === key
                ? "bg-indigo-600 text-white ring-indigo-600"
                : "bg-white text-slate-700 ring-slate-300 hover:bg-slate-50"
            }`}
          >
            {options[key]}
          </button>
        ))}
      </div>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </fieldset>
  );
}
