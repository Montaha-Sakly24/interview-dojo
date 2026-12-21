import { Suspense } from "react";

import { Spinner } from "@/components/ui";

import { InterviewView } from "./interview-view";

// The id is only known at request time: the client view reads it inside Suspense.
export default function InterviewPage() {
  return (
    <Suspense fallback={<Spinner className="size-6 text-slate-400" />}>
      <InterviewView />
    </Suspense>
  );
}
