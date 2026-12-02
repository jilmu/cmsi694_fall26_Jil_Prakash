// Client for GET /api/requirements/{visa_type} (backend/api/routes/requirements.py).

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface RequirementItem {
  id: string;
  slug: string;
  title: string;
  text: string;
  purpose: string | null;
  step_order: number | null;
  source_url: string;
  source_title: string;
  verified_date: string;
}

export interface VisaRequirements {
  visa_type: string;
  eligibility: RequirementItem[];
  documents: RequirementItem[];
  process_steps: RequirementItem[];
  counts: { eligibility: number; documents: number; process_steps: number };
  last_verified: string;
}

export class RequirementsError extends Error {
  constructor(message: string, public status?: number) {
    super(message);
  }
}

export async function getRequirements(visaType: string): Promise<VisaRequirements> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/requirements/${encodeURIComponent(visaType)}`);
  } catch {
    throw new RequirementsError("Could not reach the server. It may be starting up - please try again in a minute.");
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new RequirementsError(body?.detail || `Request failed (${res.status})`, res.status);
  }
  return res.json();
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** True only when an item has everything needed to cite it: an https link, a title and a date. */
export function hasCitation(item: Partial<RequirementItem>): boolean {
  if (!item.source_url || !item.source_title?.trim() || !item.verified_date) return false;
  if (!ISO_DATE.test(item.verified_date)) return false;
  try {
    return new URL(item.source_url).protocol === "https:";
  } catch {
    return false;
  }
}

export function formatDate(iso: string): string {
  // Dates are plain YYYY-MM-DD; format without timezone shifts.
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export const VISA_NAMES: Record<string, string> = {
  "F-1": "F-1 student visa",
  "H-1B": "H-1B specialty occupation work visa",
};
