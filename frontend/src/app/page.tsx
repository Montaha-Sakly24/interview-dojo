"use client";

import { ButtonLink } from "@/components/ui";
import { useAuth } from "@/lib/auth";

const AGENTS = [
  { name: "Interviewer", text: "Plans topics from your CV and the job offer, asks questions and follows up when an answer is thin." },
  { name: "Evaluator", text: "Scores every answer on relevance, depth, structure and communication, from 1 to 5." },
  { name: "Coach", text: "Gives feedback and concrete tips after each answer, and writes your final report." },
];

export default function Home() {
  const { user } = useAuth();
  return (
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col justify-center px-4 py-16">
      <p className="text-sm font-medium text-indigo-600">🥋 Interview Dojo</p>
      <h1 className="mt-3 text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl">
        Practice job interviews with a team of AI agents.
      </h1>
      <p className="mt-4 max-w-2xl text-lg text-slate-600">
        Upload your CV, paste a job offer, and get an adaptive interview with feedback after every answer and a
        final report to track your progress. Runs on a local LLM: your data stays on your machine.
      </p>
      <div className="mt-8 flex gap-3">
        {user ? (
          <ButtonLink href="/dashboard">Go to dashboard</ButtonLink>
        ) : (
          <>
            <ButtonLink href="/register">Create an account</ButtonLink>
            <ButtonLink href="/login" variant="secondary">Sign in</ButtonLink>
          </>
        )}
      </div>
      <div className="mt-14 grid gap-4 sm:grid-cols-3">
        {AGENTS.map((agent) => (
          <div key={agent.name} className="rounded-xl bg-white p-5 shadow-sm ring-1 ring-slate-200">
            <h2 className="font-semibold text-slate-900">{agent.name}</h2>
            <p className="mt-1 text-sm text-slate-600">{agent.text}</p>
          </div>
        ))}
      </div>
    </main>
  );
}
