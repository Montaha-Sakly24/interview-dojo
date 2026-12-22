"use client";

// A stylized AI recruiter, not a realistic human: nobody should think they are
// talking to a person, and a drawing avoids the "uncanny valley" of fake faces.

export type AvatarState = "idle" | "speaking" | "listening" | "thinking";

const LABELS: Record<AvatarState, string> = {
  idle: "Ready",
  speaking: "Speaking",
  listening: "Listening",
  thinking: "Thinking",
};

export function RecruiterAvatar({ state, level = 0 }: { state: AvatarState; level?: number }) {
  // While listening, the ring follows the candidate's voice.
  const ring = state === "listening" ? 1 + level * 0.25 : 1;
  return (
    <div className="relative flex size-full flex-col items-center justify-center gap-4">
      <div className="relative">
        <div
          className={`absolute inset-0 rounded-full transition-transform duration-100 ${
            state === "speaking"
              ? "animate-ping bg-indigo-400/30"
              : state === "listening"
                ? "bg-emerald-400/25"
                : "bg-transparent"
          }`}
          style={{ transform: `scale(${ring})` }}
        />
        <svg viewBox="0 0 120 120" className="relative size-36 sm:size-44" role="img" aria-label={`AI recruiter: ${LABELS[state]}`}>
          <circle cx="60" cy="60" r="56" className="fill-indigo-600" />
          <circle cx="60" cy="60" r="56" className="fill-none stroke-white/20" strokeWidth="2" />
          {/* eyes: blink now and then; look up while thinking */}
          <g className={state === "thinking" ? "-translate-y-1" : ""} style={{ transition: "transform 300ms" }}>
            <ellipse cx="43" cy="52" rx="6" ry="7" className="animate-[blink_5s_infinite] fill-white" style={{ transformOrigin: "43px 52px" }} />
            <ellipse cx="77" cy="52" rx="6" ry="7" className="animate-[blink_5s_infinite] fill-white" style={{ transformOrigin: "77px 52px" }} />
          </g>
          {/* mouth: opens and closes while speaking */}
          {state === "speaking" ? (
            <ellipse cx="60" cy="82" rx="12" ry="7" className="animate-[talk_0.32s_ease-in-out_infinite_alternate] fill-white" style={{ transformOrigin: "60px 82px" }} />
          ) : (
            <path d="M46 80 Q60 90 74 80" className="fill-none stroke-white" strokeWidth="4" strokeLinecap="round" />
          )}
        </svg>
      </div>
      <div className="text-center">
        <p className="font-medium text-white">AI Recruiter</p>
        <p className="flex items-center justify-center gap-1.5 text-sm text-slate-300">
          {state === "thinking" ? (
            <span className="flex gap-0.5" aria-hidden>
              {[0, 150, 300].map((d) => (
                <span key={d} className="size-1.5 animate-bounce rounded-full bg-slate-300" style={{ animationDelay: `${d}ms` }} />
              ))}
            </span>
          ) : (
            <span className={`size-2 rounded-full ${state === "listening" ? "bg-emerald-400" : state === "speaking" ? "bg-indigo-300" : "bg-slate-500"}`} />
          )}
          {LABELS[state]}
        </p>
      </div>
    </div>
  );
}
