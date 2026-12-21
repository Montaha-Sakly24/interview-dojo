"use client";

import Link from "next/link";
import { useState } from "react";

import { formatDate } from "@/lib/format";
import type { Progress } from "@/lib/types";

const W = 640;
const H = 220;
const PAD = { top: 16, right: 16, bottom: 28, left: 32 };

/** One series (overall score over time): a thin line, markers, hover tooltip and a table view. */
export function ProgressChart({ progress }: { progress: Progress }) {
  const [hover, setHover] = useState<number | null>(null);
  const [asTable, setAsTable] = useState(false);
  const points = progress.points;

  const x = (i: number) =>
    points.length === 1 ? (PAD.left + W - PAD.right) / 2 : PAD.left + (i * (W - PAD.left - PAD.right)) / (points.length - 1);
  const y = (score: number) => PAD.top + ((5 - score) * (H - PAD.top - PAD.bottom)) / 4;
  const path = points.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p.overall_score)}`).join(" ");
  const active = hover === null ? null : points[hover];

  return (
    <div>
      <div className="mb-2 flex justify-end">
        <button onClick={() => setAsTable(!asTable)} className="text-xs text-slate-500 underline hover:text-slate-700">
          {asTable ? "Show chart" : "Show as table"}
        </button>
      </div>

      {asTable ? (
        <table className="w-full text-sm">
          <thead className="text-left text-slate-500">
            <tr>
              <th className="py-1 font-normal">Date</th>
              <th className="py-1 text-right font-normal">Overall</th>
              <th className="py-1 text-right font-normal">Depth</th>
              <th className="py-1 text-right font-normal">Structure</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {points.map((p) => (
              <tr key={p.interview_id} className="border-t border-slate-100">
                <td className="py-1">
                  <Link href={`/interviews/${p.interview_id}/report`} className="text-indigo-700 hover:underline">
                    {formatDate(p.completed_at)}
                  </Link>
                </td>
                <td className="py-1 text-right font-medium">{p.overall_score.toFixed(2)}</td>
                <td className="py-1 text-right">{p.criteria_scores.depth.toFixed(2)}</td>
                <td className="py-1 text-right">{p.criteria_scores.structure.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div className="relative">
          <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Overall interview score over time, 1 to 5">
            {[1, 2, 3, 4, 5].map((s) => (
              <g key={s}>
                <line x1={PAD.left} x2={W - PAD.right} y1={y(s)} y2={y(s)} className="stroke-slate-200" strokeWidth={1} />
                <text x={PAD.left - 10} y={y(s) + 4} textAnchor="end" className="fill-slate-400 text-[11px]">
                  {s}
                </text>
              </g>
            ))}
            {active && hover !== null && (
              <line x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={H - PAD.bottom} className="stroke-slate-300" strokeDasharray="3 3" />
            )}
            <path d={path} fill="none" className="stroke-indigo-600" strokeWidth={2} strokeLinejoin="round" />
            {points.map((p, i) => (
              <g key={p.interview_id}>
                <circle cx={x(i)} cy={y(p.overall_score)} r={hover === i ? 6 : 4.5} className="fill-indigo-600 stroke-white" strokeWidth={2} />
                {/* Hit target bigger than the mark. */}
                <rect
                  x={x(i) - 20}
                  y={PAD.top}
                  width={40}
                  height={H - PAD.top - PAD.bottom}
                  fill="transparent"
                  onMouseEnter={() => setHover(i)}
                  onMouseLeave={() => setHover(null)}
                />
              </g>
            ))}
            {points.length > 0 && (
              <>
                <text x={x(0)} y={H - 8} textAnchor={points.length === 1 ? "middle" : "start"} className="fill-slate-400 text-[11px]">
                  {formatDate(points[0].completed_at)}
                </text>
                {points.length > 1 && (
                  <text x={x(points.length - 1)} y={H - 8} textAnchor="end" className="fill-slate-400 text-[11px]">
                    {formatDate(points[points.length - 1].completed_at)}
                  </text>
                )}
              </>
            )}
          </svg>
          {active && hover !== null && (
            <div
              className="pointer-events-none absolute -translate-x-1/2 -translate-y-full rounded-lg bg-slate-900 px-3 py-2 text-xs text-white shadow-lg"
              style={{ left: `${(x(hover) / W) * 100}%`, top: `${(y(active.overall_score) / H) * 100 - 4}%` }}
            >
              <div className="font-semibold tabular-nums">{active.overall_score.toFixed(2)} / 5</div>
              <div className="text-slate-300">{formatDate(active.completed_at)}</div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
