// Intake form (Sprint 1): types, client-side validation and API calls.
// Validation mirrors backend/schemas/intake.py — the server re-validates every submission.

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type Intent = "study" | "work";
export type OfferStatus = "have_offer" | "interviewing" | "no_offer";
export type Sponsorship = "yes" | "no" | "unsure";

export interface Option {
  value: string;
  label: string;
}

export interface IntakeOptions {
  countries: Option[];
  current_statuses: Option[];
  intents: Option[];
  offer_statuses: Option[];
  sponsorship_statuses?: Option[];
  text_min_length: number;
  text_max_length: number;
}

export interface IntakeValues {
  nationality: string;
  current_status: string;
  intent: "" | Intent;
  school: string;
  program: string;
  job_title: string;
  offer_status: "" | OfferStatus;
  h1b_sponsor: "" | Sponsorship; // optional, asked only with a job offer
}

export type IntakeField = keyof IntakeValues;
export type IntakeErrors = Partial<Record<IntakeField, string>>;

export interface IntakeCreated {
  id: string;
  session_id: string;
  created_at: string;
  message: string;
}

export const EMPTY_INTAKE: IntakeValues = {
  nationality: "",
  current_status: "",
  intent: "",
  school: "",
  program: "",
  job_title: "",
  offer_status: "",
  h1b_sponsor: "",
};

export const SPONSORSHIP_OPTIONS: Option[] = [
  { value: "yes", label: "Yes, they will sponsor an H-1B" },
  { value: "no", label: "No, they can't or won't sponsor an H-1B" },
  { value: "unsure", label: "I'm not sure" },
];

// ---------------------------------------------------------------------------
// Validation
// ---------------------------------------------------------------------------

// RegExp constructor: tsconfig targets ES5, which rejects the `u` flag in literals.
const ALLOWED_TEXT = new RegExp("^[\\p{L}\\p{M}\\p{N}\\s&'’.,\\-()/+#:]+$", "u");
const HAS_ALNUM = new RegExp("[\\p{L}\\p{N}]", "u");

export function normalizeText(value: string): string {
  return value.normalize("NFC").trim().replace(/\s+/g, " ");
}

export function validateText(
  raw: string,
  label: string,
  min: number,
  max: number
): string | undefined {
  const value = normalizeText(raw);
  if (!value) return `${label} is required`;
  if (value.length < min) return `${label} must be at least ${min} characters`;
  if (value.length > max) return `${label} must be at most ${max} characters`;
  if (!ALLOWED_TEXT.test(value))
    return `${label} contains unsupported characters (letters, numbers, spaces and & ' . , - ( ) / + # : are allowed)`;
  if (!HAS_ALNUM.test(value)) return `${label} must contain letters or numbers`;
  return undefined;
}

export function validateIntake(values: IntakeValues, options: IntakeOptions): IntakeErrors {
  const errors: IntakeErrors = {};
  const { text_min_length: min, text_max_length: max } = options;
  const allowed = (list: Option[], v: string) => list.some((o) => o.value === v);

  if (!values.nationality) errors.nationality = "Nationality is required";
  else if (!allowed(options.countries, values.nationality))
    errors.nationality = "Select a nationality from the list";

  if (!values.current_status) errors.current_status = "Current status is required";
  else if (!allowed(options.current_statuses, values.current_status))
    errors.current_status = "Select a status from the list";

  if (!values.intent) errors.intent = "Choose study or work";

  if (values.intent === "study") {
    const school = validateText(values.school, "School", min, max);
    const program = validateText(values.program, "Program", min, max);
    if (school) errors.school = school;
    if (program) errors.program = program;
  }

  if (values.intent === "work") {
    const jobTitle = validateText(values.job_title, "Job title", min, max);
    if (jobTitle) errors.job_title = jobTitle;
    if (!values.offer_status) errors.offer_status = "Offer status is required";
  }

  return errors;
}

/** Build the API payload, sending only the fields for the chosen branch. */
export function toPayload(values: IntakeValues, sessionId?: string) {
  const base = {
    ...(sessionId ? { session_id: sessionId } : {}),
    nationality: values.nationality,
    current_status: values.current_status,
    intent: values.intent,
  };
  return values.intent === "study"
    ? { ...base, school: normalizeText(values.school), program: normalizeText(values.program) }
    : {
        ...base,
        job_title: normalizeText(values.job_title),
        offer_status: values.offer_status,
        ...(values.offer_status === "have_offer" && values.h1b_sponsor ? { h1b_sponsor: values.h1b_sponsor } : {}),
      };
}

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export class IntakeSubmitError extends Error {
  constructor(message: string, public fieldErrors: IntakeErrors = {}) {
    super(message);
  }
}

export async function getIntakeOptions(): Promise<IntakeOptions> {
  const res = await fetch(`${API_BASE}/api/intake/options`);
  if (!res.ok) throw new Error(`Could not load form options (${res.status})`);
  return res.json();
}

export async function submitIntake(
  values: IntakeValues,
  sessionId?: string
): Promise<IntakeCreated> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/intake`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(toPayload(values, sessionId)),
    });
  } catch {
    throw new IntakeSubmitError("Could not reach the server. Check your connection and try again.");
  }

  if (res.ok) return res.json();

  const body = await res.json().catch(() => null);
  const fieldErrors: IntakeErrors = {};
  const general: string[] = [];
  for (const err of body?.errors ?? []) {
    if (err.field && err.field in EMPTY_INTAKE) fieldErrors[err.field as IntakeField] = err.message;
    else general.push(err.message);
  }
  throw new IntakeSubmitError(
    general.join(". ") || body?.detail || `Submission failed (${res.status})`,
    fieldErrors
  );
}

export interface IntakeRecord {
  id: string;
  nationality: string;
  current_status: string;
  intent: Intent;
  school: string | null;
  program: string | null;
  job_title: string | null;
  offer_status: OfferStatus | null;
  h1b_sponsor?: Sponsorship | null;
}

/** Load stored answers so a user sent back from the results page can fix them. */
export async function getIntake(id: string): Promise<IntakeRecord> {
  const res = await fetch(`${API_BASE}/api/intake/${encodeURIComponent(id)}`);
  if (!res.ok) throw new Error(`Could not load your previous answers (${res.status})`);
  return res.json();
}

export function valuesFromRecord(record: IntakeRecord): IntakeValues {
  return {
    nationality: record.nationality,
    current_status: record.current_status,
    intent: record.intent,
    school: record.school ?? "",
    program: record.program ?? "",
    job_title: record.job_title ?? "",
    offer_status: record.offer_status ?? "",
    h1b_sponsor: record.h1b_sponsor ?? "",
  };
}

export function getSessionId(): string | undefined {
  try {
    const key = "visapath_session_id";
    let id = localStorage.getItem(key);
    if (!id) {
      id = crypto.randomUUID();
      localStorage.setItem(key, id);
    }
    return id;
  } catch {
    return undefined; // server generates one
  }
}
