import Link from "next/link";
import { HelpCircle, PencilLine } from "lucide-react";
import Suggestions from "@/components/catalog/Suggestions";
import type { MatchResult } from "@/lib/results";

/** Shown when the matcher returns 'undetermined': says exactly what is missing and links back to fix it. */
export default function NoMatch({ match }: { match: MatchResult }) {
  const fix = match.missing_fields.map((m) => m.field).join(",");
  const href = `/intake?from=${encodeURIComponent(match.profile_id)}${fix ? `&fix=${encodeURIComponent(fix)}` : ""}`;

  return (
    <>
    <div
      data-testid="no-match"
      className="rounded-2xl border-2 border-dashed border-amber-300 bg-amber-50 p-6 sm:p-8"
    >
      <div className="flex items-start gap-3">
        <HelpCircle className="w-7 h-7 flex-none text-amber-600" />
        <div className="min-w-0">
          <h1 className="text-2xl font-bold text-slate-900">We can&apos;t recommend a visa yet</h1>
          <p className="mt-2 text-slate-700">{match.reason}</p>
        </div>
      </div>

      {match.missing_fields.length > 0 && (
        <div className="mt-6">
          <h2 className="text-sm font-semibold text-slate-900 mb-2">What we still need</h2>
          <ul className="space-y-2">
            {match.missing_fields.map((m) => (
              <li key={m.field} className="rounded-lg bg-white border border-amber-200 px-4 py-3 text-sm">
                <span className="font-medium text-slate-900">{m.label}: </span>
                <span className="text-slate-700">{m.message}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <Link
        href={href}
        className="mt-6 inline-flex items-center gap-2 rounded-xl bg-amber-600 px-5 py-3 text-sm font-semibold text-white hover:bg-amber-700"
      >
        <PencilLine className="w-4 h-4" />
        Edit my answers
      </Link>
    </div>
    <Suggestions suggestions={match.suggestions ?? []} />
    </>
  );
}
