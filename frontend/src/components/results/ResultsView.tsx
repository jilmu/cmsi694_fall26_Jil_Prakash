"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, BadgeCheck, Loader2, RotateCcw } from "lucide-react";
import Suggestions from "@/components/catalog/Suggestions";
import Disclaimer from "./Disclaimer";
import NoMatch from "./NoMatch";
import RequirementsChecklist from "./RequirementsChecklist";
import { formatDate, VISA_NAMES } from "@/lib/requirements";
import { loadResults, type ResultsData } from "@/lib/results";

type State =
  | { status: "loading" }
  | { status: "error"; message: string; retryable: boolean }
  | { status: "ready"; data: ResultsData };

export default function ResultsView({ profileId }: { profileId: string }) {
  const [state, setState] = useState<State>({ status: "loading" });

  const load = useCallback(() => {
    setState({ status: "loading" });
    loadResults(profileId)
      .then((data) => setState({ status: "ready", data }))
      .catch((err) => {
        // MatchError and RequirementsError both carry the HTTP status.
        const status = (err as { status?: number } | null)?.status;
        setState({
          status: "error",
          message: err instanceof Error ? err.message : "Something went wrong loading your results.",
          retryable: status !== 404 && status !== 422,
        });
      });
  }, [profileId]);

  useEffect(load, [load]);

  return (
    <div className="max-w-3xl mx-auto px-4 py-8 sm:py-10">
      {state.status === "loading" ? (
        <div role="status" className="flex flex-col items-center gap-3 py-20 text-slate-500">
          <Loader2 className="w-7 h-7 animate-spin" />
          <p className="text-sm">Matching your answers to a visa…</p>
        </div>
      ) : state.status === "error" ? (
        <div role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-6">
          <div className="flex items-start gap-3">
            <AlertTriangle className="w-6 h-6 flex-none text-red-600" />
            <div className="min-w-0">
              <h1 className="text-lg font-semibold text-slate-900">We couldn&apos;t load your results</h1>
              <p className="mt-1 text-sm text-red-700">{state.message}</p>
              <div className="mt-4 flex flex-wrap gap-3">
                {state.retryable && (
                  <button
                    onClick={load}
                    className="inline-flex items-center gap-2 rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700"
                  >
                    <RotateCcw className="w-4 h-4" /> Try again
                  </button>
                )}
                <Link href="/intake" className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50">
                  Back to the form
                </Link>
              </div>
            </div>
          </div>
        </div>
      ) : state.data.kind === "undetermined" ? (
        <NoMatch match={state.data.match} />
      ) : (
        <Matched data={state.data} />
      )}

      <Disclaimer />
    </div>
  );
}

function Matched({ data }: { data: Extract<ResultsData, { kind: "matched" }> }) {
  const { match, requirements } = data;
  const name = VISA_NAMES[requirements.visa_type] ?? `${requirements.visa_type} visa`;

  return (
    <>
      <div data-testid="match-banner" className="mb-8 rounded-2xl border border-green-200 bg-green-50 p-6">
        <div className="flex items-start gap-3">
          <BadgeCheck className="w-7 h-7 flex-none text-green-600" />
          <div className="min-w-0">
            <p className="text-sm font-medium text-green-800">Your best match</p>
            <h1 className="text-2xl sm:text-3xl font-bold text-slate-900">{requirements.visa_type}</h1>
            <p className="text-slate-700">{name}</p>
            <p className="mt-2 text-sm text-slate-600">{match.reason}</p>
          </div>
        </div>
      </div>

      <p className="mb-6 text-sm text-slate-600">
        Every item below links to the official government page it comes from. Information last verified{" "}
        {formatDate(requirements.last_verified)}.{" "}
        <Link href="/intake" className="font-medium text-brand-600 hover:text-brand-700">
          Start over
        </Link>
      </p>

      <RequirementsChecklist data={requirements} />
      <Suggestions suggestions={match.suggestions ?? []} title="Other visas you could also look into" />
    </>
  );
}
