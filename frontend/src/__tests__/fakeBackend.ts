// In-memory stand-in for the VisaPath API, shaped like the real responses
// (see backend/tests/test_e2e_flow.py for the same flow against the real API).

import { vi } from "vitest";
import type { RequirementItem, VisaRequirements } from "@/lib/requirements";
import type { MatchResult } from "@/lib/results";
import type { Catalog, CatalogEntry, Suggestion } from "@/lib/catalog";

const cite = (url: string, title: string) => ({
  source_url: url,
  source_title: title,
  verified_date: "2026-10-27",
});
const USCIS = cite("https://www.uscis.gov/working-in-the-united-states/h-1b-specialty-occupations", "H-1B Specialty Occupations - USCIS");
const STATE = cite("https://travel.state.gov/content/travel/en/us-visas/study/student-visa.html", "Student Visa - Travel.State.Gov");

let n = 0;
function item(fields: Partial<RequirementItem> & Pick<RequirementItem, "slug" | "title">, source = USCIS): RequirementItem {
  return { id: `item-${++n}`, text: `${fields.title} explained.`, purpose: null, step_order: null, ...source, ...fields };
}

export const REQUIREMENTS: Record<string, VisaRequirements> = {
  "F-1": {
    visa_type: "F-1",
    eligibility: [item({ slug: "sevp-approved-school", title: "Accepted by an SEVP-approved school" }, STATE)],
    documents: [item({ slug: "form-i-20", title: "Form I-20", purpose: "Proves your school accepted you." }, STATE)],
    process_steps: [
      item({ slug: "apply", title: "Apply to an SEVP-approved school", step_order: 1 }, STATE),
      item({ slug: "pay-sevis-fee", title: "Pay the I-901 SEVIS fee", step_order: 2 }, STATE),
    ],
    counts: { eligibility: 1, documents: 1, process_steps: 2 },
    last_verified: "2026-10-12",
  },
  "H-1B": {
    visa_type: "H-1B",
    eligibility: [
      item({ slug: "specialty-occupation", title: "Job in a specialty occupation" }),
      // Bad data: must never render, because it has no citation.
      item({ slug: "uncited", title: "Uncited requirement", source_url: "", verified_date: "" }),
    ],
    documents: [item({ slug: "form-i-129", title: "Form I-129, Petition for a Nonimmigrant Worker", purpose: "The employer's petition." })],
    process_steps: [item({ slug: "employer-files-i-129", title: "Employer files Form I-129 with USCIS", step_order: 1 })],
    counts: { eligibility: 2, documents: 1, process_steps: 1 },
    last_verified: "2026-10-27",
  },
};

export const OPTIONS = {
  countries: [{ value: "IN", label: "India" }, { value: "NG", label: "Nigeria" }],
  current_statuses: [{ value: "in_home_country", label: "Living in my home country" }],
  intents: [{ value: "study", label: "Study" }, { value: "work", label: "Work" }],
  offer_statuses: [
    { value: "have_offer", label: "I have a job offer" },
    { value: "no_offer", label: "No offer yet" },
  ],
  text_min_length: 2,
  text_max_length: 120,
};

type Profile = Record<string, string | null> & { id: string };

const entry = (code: string, name: string, category: CatalogEntry["category"], extra: Partial<CatalogEntry> = {}): CatalogEntry => ({
  code, name, category, summary: `${name} summary.`, requirements: [`${code} requirement.`], who_applies: null, stay: null,
  dependents: null, nationalities: null, nationality_note: null, needs_job_offer: null, full_checklist: false,
  source_url: `https://www.uscis.gov/${code.toLowerCase()}`, source_title: `${code} - USCIS`, verified_date: "2026-12-11", ...extra,
});

export const CATALOG: Catalog = {
  count: 4,
  categories: [
    { key: "work", label: "Work", entries: [
      entry("H-1B", "H-1B specialty occupation work visa", "work", { full_checklist: true }),
      entry("TN", "TN USMCA professionals (Canada and Mexico)", "work", { nationalities: ["CA", "MX"], nationality_note: "Citizens of Canada and Mexico only." }),
      entry("O-1", "O-1 individuals with extraordinary ability", "work"),
    ] },
    { key: "green_card", label: "Green cards (permanent residence)", entries: [entry("EB-2", "EB-2 green card", "green_card")] },
  ],
};

const SUGGESTIONS: Suggestion[] = [
  { code: "L-1A", name: "L-1A intracompany transferee", category: "work", why: "Transfers a manager.", condition: "if your employer moves you", source_url: "https://www.uscis.gov/l-1a", source_title: "L-1A - USCIS", full_checklist: false },
  { code: "EB-3", name: "EB-3 green card", category: "green_card", why: "A green card through a job offer.", condition: "if your employer will sponsor a green card", source_url: "https://www.uscis.gov/eb-3", source_title: "EB-3 - USCIS", full_checklist: false },
];

function match(p: Profile): MatchResult {
  const base = { profile_id: p.id, decision_id: `decision-${p.id}`, rules_version: "test", missing_fields: [] };
  if (p.intent === "study") {
    return { ...base, status: "matched", visa_type: "F-1", rule_id: "R3_study_f1", reason: "You want to study." };
  }
  if (p.offer_status === "have_offer" && p.h1b_sponsor === "no") {
    return {
      ...base, status: "undetermined", visa_type: null, rule_id: "R5_no_h1b_sponsor",
      reason: "An H-1B can only be filed by your employer, and you said your employer can't sponsor one.",
      suggestions: SUGGESTIONS,
    };
  }
  if (p.offer_status === "have_offer") {
    return { ...base, status: "matched", visa_type: "H-1B", rule_id: "R4_work_h1b", reason: "You have a job offer." };
  }
  return {
    ...base,
    status: "undetermined",
    visa_type: null,
    rule_id: "R4_work_incomplete",
    reason: "An H-1B work visa needs a confirmed job offer.",
    missing_fields: [{ field: "offer_status", label: "Job offer", message: "H-1B needs a U.S. employer to file a petition for you, so you need a job offer." }],
  };
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

/** Install a fetch mock. `fail` lets a test break one endpoint (e.g. "match" -> 500). */
export function installFakeBackend(fail: Partial<Record<"match" | "requirements", number | "network">> = {}) {
  const profiles = new Map<string, Profile>();
  const calls: string[] = [];

  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input));
    const path = url.pathname;
    const method = init?.method ?? "GET";
    calls.push(`${method} ${path}`);

    if (path === "/api/intake/options") return json(200, OPTIONS);
    if (path === "/api/catalog") return json(200, CATALOG);
    if (path === "/api/intake" && method === "POST") {
      const id = `profile-${profiles.size + 1}`;
      profiles.set(id, { id, ...JSON.parse(String(init?.body)) });
      return json(201, { id, session_id: "s", created_at: "2026-10-27T00:00:00", message: "ok" });
    }
    const intake = path.match(/^\/api\/intake\/(.+)$/);
    if (intake) {
      const p = profiles.get(decodeURIComponent(intake[1]));
      return p ? json(200, { school: null, program: null, job_title: null, offer_status: null, ...p }) : json(404, { detail: "Intake submission not found" });
    }
    const m = path.match(/^\/api\/match\/(.+)$/);
    if (m) {
      if (fail.match === "network") throw new TypeError("Failed to fetch");
      if (fail.match) return json(fail.match, { detail: "Internal error" });
      const p = profiles.get(decodeURIComponent(m[1]));
      return p ? json(200, match(p)) : json(404, { detail: `No intake profile found with ID ${m[1]}` });
    }
    const r = path.match(/^\/api\/requirements\/(.+)$/);
    if (r) {
      if (fail.requirements === "network") throw new TypeError("Failed to fetch");
      if (fail.requirements) return json(fail.requirements, { detail: "Requirements service unavailable" });
      const data = REQUIREMENTS[decodeURIComponent(r[1])];
      return data ? json(200, data) : json(404, { detail: "Unsupported visa type" });
    }
    return json(404, { detail: "Not found" });
  });

  vi.stubGlobal("fetch", fetchMock);
  return { profiles, calls, fetchMock, heal: () => { delete fail.match; delete fail.requirements; } };
}
