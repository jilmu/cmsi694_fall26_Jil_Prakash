// Client for the assistant API (backend/api/routes/assistant.py). Since Sprint 5 the
// conversation lives server-side; the browser only keeps the session ID.

import type { Suggestion } from "./catalog";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type ReplyKind =
  | "clarify"
  | "matched"
  | "no_match"
  | "answer"
  | "not_found"
  | "declined"
  | "use_form"
  | "unverified"
  | "suggestions";

export interface AssistantState {
  profile: Record<string, string>;
  asking_for: string | null;
  pending_question: string | null;
  profile_id: string | null;
  visa_type: string | null;
  excluded_visas?: string[];
}

export interface Citation {
  title: string;
  source_title: string;
  source_url: string;
  verified_date: string;
}

export interface Verification {
  status: "verified" | "regenerated" | "unverified" | "quoted";
  detail: string | null;
}

export interface AssistantReply {
  kind: ReplyKind;
  reply: string;
  citations: Citation[];
  match: { status: string; visa_type: string | null; profile_id: string; reason: string } | null;
  asked: { field: string; label: string } | null;
  guardrail: string | null;
  verification: Verification | null;
  suggestions?: Suggestion[];
  session_id: string | null;
  request_id: string | null;
  state: AssistantState;
}

export interface SessionHistory {
  session_id: string;
  state: AssistantState;
  messages: Array<{ role: "user" | "assistant"; content: string; reply: AssistantReply | null }>;
}

export const EMPTY_STATE: AssistantState = {
  profile: {},
  asking_for: null,
  pending_question: null,
  profile_id: null,
  visa_type: null,
};

export const MESSAGE_MAX_LENGTH = 1000;

export class AssistantError extends Error {}

export async function sendAssistantMessage(message: string, sessionId: string | null): Promise<AssistantReply> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/assistant/message`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, session_id: sessionId }),
    });
  } catch {
    throw new AssistantError("Could not reach the server. Check your connection and try again.");
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    const detail = body?.errors?.[0]?.message || body?.detail;
    throw new AssistantError(typeof detail === "string" ? detail : `Something went wrong (${res.status}). Please try again.`);
  }
  return res.json();
}

/** The conversation so far; null if the server doesn't know this session (404).
 * Throws AssistantError when the server can't be reached, so the caller keeps the session. */
export async function getSessionHistory(sessionId: string): Promise<SessionHistory | null> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/assistant/sessions/${encodeURIComponent(sessionId)}`);
  } catch {
    throw new AssistantError("Could not reach the server.");
  }
  if (res.status === 404) return null;
  if (!res.ok) throw new AssistantError(`Could not load the conversation (${res.status}).`);
  return res.json();
}

// One conversation per browser tab, kept across reloads.
const SESSION_KEY = "visapath_assistant_session";

export function loadSessionId(): string | null {
  try {
    return sessionStorage.getItem(SESSION_KEY);
  } catch {
    return null;
  }
}

export function saveSessionId(id: string | null): void {
  try {
    if (id) sessionStorage.setItem(SESSION_KEY, id);
    else sessionStorage.removeItem(SESSION_KEY);
  } catch {
    // storage unavailable (private mode): the conversation just won't survive a reload
  }
}

/** Thumbs up/down on one reply. Never throws: feedback must not get in the way. */
export async function sendFeedback(
  sessionId: string,
  requestId: string,
  helpful: boolean,
  comment?: string
): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/api/assistant/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, request_id: requestId, helpful, comment: comment || null }),
    });
    return res.ok;
  } catch {
    return false;
  }
}

export interface SourceGroup {
  source_url: string;
  source_title: string;
  verified_date: string;
  sections: string[];
}

/** Citations grouped by page, in first-cited order: one link per official page, with the
 *  sections of it that the answer used. Keeps the oldest verified date of the page. */
export function groupCitations(citations: Citation[]): SourceGroup[] {
  const groups = new Map<string, SourceGroup>();
  for (const c of citations) {
    const g = groups.get(c.source_url);
    if (!g) {
      groups.set(c.source_url, { source_url: c.source_url, source_title: c.source_title, verified_date: c.verified_date, sections: [c.title] });
    } else {
      if (!g.sections.includes(c.title)) g.sections.push(c.title);
      if (c.verified_date < g.verified_date) g.verified_date = c.verified_date;
    }
  }
  return Array.from(groups.values());
}

// One-tap answers to the assistant's clarifying questions (fields with fixed choices).
const ANSWERS: Record<string, string[]> = {
  intent: ["I want to study", "I want to work"],
  current_status: [
    "I'm in my home country",
    "I'm in the U.S. on a student visa",
    "I'm in the U.S. on a work visa",
    "I'm in the U.S. on a visitor visa",
  ],
  offer_status: ["I have a job offer", "I'm interviewing", "I don't have a job offer yet"],
  h1b_sponsor: ["Yes, they will sponsor an H-1B", "No, they can't sponsor an H-1B", "I'm not sure"],
};

const FOLLOW_UPS: Record<string, string[]> = {
  "F-1": ["What documents do I need?", "How much is the SEVIS fee?", "Can I work after I graduate?"],
  "H-1B": ["What documents do I need?", "How long can I stay on an H-1B?", "Can my spouse work?"],
};

const OTHER_VISAS = "What other visas could fit me?";

/** Suggested next messages after `reply`: answers when it asked a fixed-choice question,
 *  else follow-up questions about the matched visa. */
export function quickReplies(reply: AssistantReply): string[] {
  if (reply.kind === "declined" || reply.kind === "use_form") return [];
  if (reply.asked) return ANSWERS[reply.asked.field] ?? [];
  const visa = reply.state.visa_type;
  if (!visa) return [];
  const followUps = FOLLOW_UPS[visa] ?? [];
  return reply.kind === "suggestions" ? followUps.slice(0, 2) : [...followUps, OTHER_VISAS];
}
