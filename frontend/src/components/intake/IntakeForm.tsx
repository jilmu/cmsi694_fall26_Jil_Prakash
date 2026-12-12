"use client";

import { useState } from "react";
import { BookOpen, Briefcase, Loader2, Send } from "lucide-react";
import {
  EMPTY_INTAKE,
  IntakeSubmitError,
  SPONSORSHIP_OPTIONS,
  getSessionId,
  submitIntake,
  validateIntake,
  type IntakeCreated,
  type IntakeErrors,
  type IntakeField,
  type IntakeOptions,
  type IntakeValues,
  type Intent,
} from "@/lib/intake";

interface IntakeFormProps {
  options: IntakeOptions;
  onSubmitted: (result: IntakeCreated) => void;
  initialValues?: IntakeValues;
  /** Fields to highlight on load, e.g. the ones the matcher said were missing. */
  initialErrors?: IntakeErrors;
}

const BRANCH_FIELDS: Record<Intent, IntakeField[]> = {
  study: ["school", "program"],
  work: ["job_title", "offer_status", "h1b_sponsor"],
};

export default function IntakeForm({ options, onSubmitted, initialValues, initialErrors }: IntakeFormProps) {
  const [values, setValues] = useState<IntakeValues>(initialValues ?? EMPTY_INTAKE);
  const [touched, setTouched] = useState<Partial<Record<IntakeField, boolean>>>({});
  const [attempted, setAttempted] = useState(false);
  const [serverErrors, setServerErrors] = useState<IntakeErrors>(initialErrors ?? {});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const clientErrors = validateIntake(values, options);
  const errorFor = (field: IntakeField) =>
    serverErrors[field] ?? ((attempted || touched[field]) ? clientErrors[field] : undefined);

  function update(field: IntakeField, value: string) {
    setValues((v) => ({ ...v, [field]: value }));
    setServerErrors((e) => ({ ...e, [field]: undefined }));
  }

  function chooseIntent(intent: Intent) {
    // Clear the other branch so hidden answers are never submitted.
    const other = intent === "study" ? "work" : "study";
    setValues((v) => ({
      ...v,
      intent,
      ...Object.fromEntries(BRANCH_FIELDS[other].map((f) => [f, ""])),
    }));
    setTouched((t) => ({ ...t, intent: true }));
    setServerErrors({});
  }

  const blur = (field: IntakeField) => () => setTouched((t) => ({ ...t, [field]: true }));

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setAttempted(true);
    setFormError(null);
    if (Object.keys(clientErrors).length > 0) {
      setFormError("Please fix the highlighted fields.");
      return;
    }
    setSubmitting(true);
    try {
      onSubmitted(await submitIntake(values, getSessionId()));
    } catch (err) {
      if (err instanceof IntakeSubmitError) {
        setServerErrors(err.fieldErrors);
        setFormError(
          Object.keys(err.fieldErrors).length > 0 ? "Please fix the highlighted fields." : err.message
        );
      } else {
        setFormError("Something went wrong. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 sm:p-8 space-y-6">
      {formError && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {formError}
        </div>
      )}

      <Field id="nationality" label="Nationality" error={errorFor("nationality")}>
        <select
          id="nationality"
          value={values.nationality}
          onChange={(e) => update("nationality", e.target.value)}
          onBlur={blur("nationality")}
          className={inputClass(errorFor("nationality"))}
          aria-invalid={!!errorFor("nationality")}
          aria-describedby="nationality-error"
        >
          <option value="">Select your country of citizenship</option>
          {options.countries.map((c) => (
            <option key={c.value} value={c.value}>{c.label}</option>
          ))}
        </select>
      </Field>

      <Field id="current_status" label="Current status" error={errorFor("current_status")}>
        <select
          id="current_status"
          value={values.current_status}
          onChange={(e) => update("current_status", e.target.value)}
          onBlur={blur("current_status")}
          className={inputClass(errorFor("current_status"))}
          aria-invalid={!!errorFor("current_status")}
          aria-describedby="current_status-error"
        >
          <option value="">Select your current situation</option>
          {options.current_statuses.map((s) => (
            <option key={s.value} value={s.value}>{s.label}</option>
          ))}
        </select>
      </Field>

      <fieldset>
        <legend className="block text-sm font-medium text-slate-700 mb-2">
          What do you want to do? <span className="text-red-500">*</span>
        </legend>
        <div className="grid grid-cols-2 gap-3" role="radiogroup" aria-describedby="intent-error">
          {([
            { value: "study", label: "Study", Icon: BookOpen },
            { value: "work", label: "Work", Icon: Briefcase },
          ] as const).map(({ value, label, Icon }) => {
            const selected = values.intent === value;
            return (
              <button
                key={value}
                type="button"
                role="radio"
                aria-checked={selected}
                onClick={() => chooseIntent(value)}
                className={`flex items-center justify-center gap-2 rounded-xl border-2 px-4 py-4 text-sm font-semibold transition-colors ${
                  selected
                    ? "border-brand-600 bg-brand-50 text-brand-700"
                    : errorFor("intent")
                    ? "border-red-300 text-slate-600 hover:border-slate-400"
                    : "border-slate-200 text-slate-600 hover:border-slate-300"
                }`}
              >
                <Icon className="w-5 h-5" />
                {label}
              </button>
            );
          })}
        </div>
        <ErrorText id="intent-error" error={errorFor("intent")} />
      </fieldset>

      {values.intent === "study" && (
        <div className="space-y-6 border-t border-slate-100 pt-6" data-testid="study-branch">
          <TextField id="school" label="School / University" placeholder="e.g. University of Toronto"
            value={values.school} error={errorFor("school")} max={options.text_max_length}
            onChange={(v) => update("school", v)} onBlur={blur("school")} />
          <TextField id="program" label="Program" placeholder="e.g. M.S. Computer Science"
            value={values.program} error={errorFor("program")} max={options.text_max_length}
            onChange={(v) => update("program", v)} onBlur={blur("program")} />
        </div>
      )}

      {values.intent === "work" && (
        <div className="space-y-6 border-t border-slate-100 pt-6" data-testid="work-branch">
          <TextField id="job_title" label="Job title" placeholder="e.g. Software Engineer"
            value={values.job_title} error={errorFor("job_title")} max={options.text_max_length}
            onChange={(v) => update("job_title", v)} onBlur={blur("job_title")} />
          <Field id="offer_status" label="Job offer status" error={errorFor("offer_status")}>
            <select
              id="offer_status"
              value={values.offer_status}
              onChange={(e) => update("offer_status", e.target.value)}
              onBlur={blur("offer_status")}
              className={inputClass(errorFor("offer_status"))}
              aria-invalid={!!errorFor("offer_status")}
              aria-describedby="offer_status-error"
            >
              <option value="">Select your offer status</option>
              {options.offer_statuses.map((o) => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </select>
          </Field>
          {values.offer_status === "have_offer" && (
            <Field id="h1b_sponsor" label="Will your employer sponsor an H-1B? (optional)" error={errorFor("h1b_sponsor")} optional>
              <select
                id="h1b_sponsor"
                value={values.h1b_sponsor}
                onChange={(e) => update("h1b_sponsor", e.target.value)}
                className={inputClass(errorFor("h1b_sponsor"))}
              >
                <option value="">Skip this question</option>
                {(options.sponsorship_statuses?.length ? options.sponsorship_statuses : SPONSORSHIP_OPTIONS).map((o) => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
            </Field>
          )}
        </div>
      )}

      <button
        type="submit"
        disabled={submitting}
        className="w-full flex items-center justify-center gap-2 rounded-xl bg-brand-600 px-6 py-3 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
      >
        {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
        {submitting ? "Finding your visa…" : "See my visa results"}
      </button>
    </form>
  );
}

// ---------------------------------------------------------------------------
// Small presentational helpers
// ---------------------------------------------------------------------------

function inputClass(error?: string) {
  return `w-full rounded-lg border px-3 py-2.5 text-sm text-slate-900 bg-white focus:outline-none focus:ring-2 ${
    error ? "border-red-400 focus:ring-red-200" : "border-slate-300 focus:ring-brand-200 focus:border-brand-500"
  }`;
}

function ErrorText({ id, error }: { id: string; error?: string }) {
  return error ? (
    <p id={id} className="mt-1.5 text-sm text-red-600">{error}</p>
  ) : null;
}

function Field({ id, label, error, optional, children }: { id: string; label: string; error?: string; optional?: boolean; children: React.ReactNode }) {
  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium text-slate-700 mb-1.5">
        {label} {!optional && <span className="text-red-500">*</span>}
      </label>
      {children}
      <ErrorText id={`${id}-error`} error={error} />
    </div>
  );
}

function TextField({
  id, label, placeholder, value, error, max, onChange, onBlur,
}: {
  id: string; label: string; placeholder: string; value: string; error?: string; max: number;
  onChange: (v: string) => void; onBlur: () => void;
}) {
  return (
    <Field id={id} label={label} error={error}>
      <input
        id={id}
        type="text"
        value={value}
        placeholder={placeholder}
        maxLength={max + 20 /* allow surrounding whitespace; length is checked after trimming */}
        onChange={(e) => onChange(e.target.value)}
        onBlur={onBlur}
        className={inputClass(error)}
        aria-invalid={!!error}
        aria-describedby={`${id}-error`}
      />
    </Field>
  );
}
