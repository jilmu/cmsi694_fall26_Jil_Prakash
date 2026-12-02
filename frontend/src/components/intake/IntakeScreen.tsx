"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { Loader2, MessageSquare } from "lucide-react";
import IntakeForm from "@/components/intake/IntakeForm";
import {
  getIntake,
  getIntakeOptions,
  valuesFromRecord,
  EMPTY_INTAKE,
  type IntakeErrors,
  type IntakeField,
  type IntakeOptions,
  type IntakeValues,
} from "@/lib/intake";

export default function IntakeScreen() {
  const router = useRouter();
  const params = useSearchParams();
  // Set when the results page sends the user back to fix their answers.
  const fromId = params.get("from");
  const fixFields = (params.get("fix") ?? "").split(",").filter((f) => f in EMPTY_INTAKE) as IntakeField[];

  const [options, setOptions] = useState<IntakeOptions | null>(null);
  const [initialValues, setInitialValues] = useState<IntakeValues | undefined>(undefined);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [prefillError, setPrefillError] = useState<string | null>(null);
  const [prefillDone, setPrefillDone] = useState(!fromId);

  useEffect(() => {
    getIntakeOptions()
      .then(setOptions)
      .catch(() => setLoadError("We couldn't load the form. The server may be starting up - please try again in a minute."));
  }, []);

  useEffect(() => {
    if (!fromId) return;
    getIntake(fromId)
      .then((record) => setInitialValues(valuesFromRecord(record)))
      .catch(() => setPrefillError("We couldn't load your previous answers, so the form starts empty."))
      .finally(() => setPrefillDone(true));
  }, [fromId]);

  const initialErrors: IntakeErrors = Object.fromEntries(
    fixFields.map((f) => [f, "Please update this answer"])
  );

  return (
    <div className="max-w-2xl mx-auto px-4 py-10">
      <div className="mb-8">
        <h1 className="text-3xl font-bold text-slate-900 mb-2">
          {fromId ? "Update your answers" : "Tell us about yourself"}
        </h1>
        <p className="text-slate-600">
          {fromId
            ? "Change the highlighted answers and submit again to see your visa results."
            : "A few quick questions so we can point you to the right visa and its requirements."}
        </p>
        {!fromId && (
          <Link href="/chat" className="mt-3 inline-flex items-center gap-1.5 text-sm font-medium text-brand-600 hover:text-brand-700">
            <MessageSquare className="w-4 h-4" /> Prefer to describe it in your own words? Chat with the assistant
          </Link>
        )}
      </div>

      {prefillError && (
        <div role="status" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          {prefillError}
        </div>
      )}

      {loadError ? (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {loadError}
        </div>
      ) : !options || !prefillDone ? (
        <Spinner />
      ) : (
        <IntakeForm
          options={options}
          initialValues={initialValues}
          initialErrors={initialValues ? initialErrors : undefined}
          onSubmitted={(created) => router.push(`/results/${created.id}`)}
        />
      )}
    </div>
  );
}

export function Spinner() {
  return (
    <div className="flex justify-center py-16 text-slate-400" aria-label="Loading">
      <Loader2 className="w-6 h-6 animate-spin" />
    </div>
  );
}
