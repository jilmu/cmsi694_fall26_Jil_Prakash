// Results page data (Sprint 3): GET /api/match/{profile_id}, then the matched visa's requirements.

import type { Suggestion } from "./catalog";
import { getRequirements, type VisaRequirements } from "./requirements";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface MissingField {
  field: string;
  label: string;
  message: string;
}

export interface MatchResult {
  profile_id: string;
  decision_id: string;
  status: "matched" | "undetermined";
  visa_type: string | null;
  rule_id: string;
  rules_version: string;
  reason: string;
  missing_fields: MissingField[];
  suggestions?: Suggestion[]; // other visas worth a look (visa catalog)
}

export type ResultsData =
  | { kind: "matched"; match: MatchResult; requirements: VisaRequirements }
  | { kind: "undetermined"; match: MatchResult };

export class MatchError extends Error {
  constructor(message: string, public status?: number) {
    super(message);
  }
}

export async function getMatch(profileId: string): Promise<MatchResult> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/match/${encodeURIComponent(profileId)}`);
  } catch {
    throw new MatchError("Could not reach the server. Check your connection and try again.");
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    const message =
      res.status === 404
        ? "We couldn't find those answers. They may have expired. Please fill out the form again."
        : res.status === 422
        ? "This results link is not valid. Please fill out the form again."
        : body?.detail || `Could not get your results (${res.status})`;
    throw new MatchError(message, res.status);
  }
  return res.json();
}

export async function loadResults(profileId: string): Promise<ResultsData> {
  const match = await getMatch(profileId);
  if (match.status !== "matched" || !match.visa_type) return { kind: "undetermined", match };
  return { kind: "matched", match, requirements: await getRequirements(match.visa_type) };
}
