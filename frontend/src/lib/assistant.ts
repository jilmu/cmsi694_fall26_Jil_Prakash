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
