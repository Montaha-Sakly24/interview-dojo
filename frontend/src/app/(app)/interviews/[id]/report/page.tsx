import { Suspense } from "react";

import { Spinner } from "@/components/ui";

import { ReportView } from "./report-view";

export default function ReportPage() {
  return (
    <Suspense fallback={<Spinner className="size-6 text-slate-400" />}>
      <ReportView />
    </Suspense>
  );
}
