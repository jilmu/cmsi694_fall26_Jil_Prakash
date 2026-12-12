// Client for the visa catalog (backend/api/routes/catalog.py): every common U.S. visa,
// each with who it's for, key requirements and its official page.

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type CatalogCategory = "work" | "study" | "exchange" | "visit" | "dependents" | "green_card";

export interface CatalogEntry {
  code: string;
  name: string;
  category: CatalogCategory;
  summary: string;
  requirements: string[];
  who_applies: string | null;
  stay: string | null;
  dependents: string | null;
  nationalities: string[] | null;
  nationality_note: string | null;
  needs_job_offer: boolean | null;
  full_checklist: boolean;
  source_url: string;
  source_title: string;
  verified_date: string;
}

export interface CatalogGroup {
  key: CatalogCategory;
  label: string;
  entries: CatalogEntry[];
}

export interface Catalog {
  categories: CatalogGroup[];
  count: number;
}

/** Another visa worth a look, from the matcher or the assistant. Never a match. */
export interface Suggestion {
  code: string;
  name: string;
  category: CatalogCategory;
  why: string;
  condition: string | null;
  source_url: string;
  source_title: string;
  full_checklist: boolean;
}

export class CatalogError extends Error {}

export async function getCatalog(): Promise<Catalog> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/catalog`);
  } catch {
    throw new CatalogError("Could not reach the server. It may be starting up - please try again in a minute.");
  }
  if (!res.ok) throw new CatalogError(`Could not load the visa list (${res.status})`);
  return res.json();
}

/** Case-insensitive match on code, name, summary and requirements. */
export function matchesQuery(entry: CatalogEntry, query: string): boolean {
  const q = query.trim().toLowerCase().replace(/[-\s]/g, "");
  if (!q) return true;
  const hay = [entry.code, entry.name, entry.summary, entry.nationality_note ?? "", ...entry.requirements]
    .join(" ")
    .toLowerCase()
    .replace(/[-\s]/g, "");
  return hay.includes(q);
}
