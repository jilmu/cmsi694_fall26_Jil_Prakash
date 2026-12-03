// API client functions for VisaPath

import type {
  ChatMessage,
  EligibilityResult,
  HealthStatus,
  UserProfile,
  Visa,
  VisaSearchResponse,
  VisaWithDetails,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const WS_BASE = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000";

async function apiFetch<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_BASE}${path}`;
  const response = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
    ...options,
  });

  if (!response.ok) {
    const errorBody = await response.text();
    throw new Error(
      `API error ${response.status}: ${errorBody || response.statusText}`
    );
  }

  return response.json() as Promise<T>;
}

// ---------------------------------------------------------------------------
// Health
// ---------------------------------------------------------------------------

export async function getHealth(): Promise<HealthStatus> {
  return apiFetch<HealthStatus>("/health");
}

// ---------------------------------------------------------------------------
// Visas
// ---------------------------------------------------------------------------

export async function listVisas(params?: {
  country?: string;
  category?: string;
  subcategory?: string;
  page?: number;
  page_size?: number;
}): Promise<VisaSearchResponse> {
  const searchParams = new URLSearchParams();
  if (params?.country) searchParams.set("country", params.country);
  if (params?.category) searchParams.set("category", params.category);
  if (params?.subcategory) searchParams.set("subcategory", params.subcategory);
  if (params?.page) searchParams.set("page", String(params.page));
  if (params?.page_size) searchParams.set("page_size", String(params.page_size));

  const query = searchParams.toString();
  return apiFetch<VisaSearchResponse>(`/api/visas${query ? `?${query}` : ""}`);
}

export async function searchVisas(params: {
  q: string;
  country?: string;
  page?: number;
  page_size?: number;
}): Promise<VisaSearchResponse> {
  const searchParams = new URLSearchParams();
  searchParams.set("q", params.q);
  if (params.country) searchParams.set("country", params.country);
  if (params.page) searchParams.set("page", String(params.page));
  if (params.page_size) searchParams.set("page_size", String(params.page_size));

  return apiFetch<VisaSearchResponse>(`/api/visas/search?${searchParams.toString()}`);
}

export async function getVisa(visaId: string): Promise<VisaWithDetails> {
  return apiFetch<VisaWithDetails>(`/api/visas/${visaId}`);
}

export async function checkEligibility(
  visaId: string,
  userProfile: Record<string, unknown>
): Promise<EligibilityResult> {
  return apiFetch<EligibilityResult>("/api/visas/eligibility", {
    method: "POST",
    body: JSON.stringify({ visa_id: visaId, user_profile: userProfile }),
  });
}

// ---------------------------------------------------------------------------
// Profile
// ---------------------------------------------------------------------------

export async function createProfile(profile: UserProfile): Promise<UserProfile> {
  return apiFetch<UserProfile>("/api/profile", {
    method: "POST",
    body: JSON.stringify(profile),
  });
}

export async function getProfile(userId: string): Promise<UserProfile> {
  return apiFetch<UserProfile>(`/api/profile/${userId}`);
}

export async function updateProfile(
  userId: string,
  updates: Partial<UserProfile>
): Promise<UserProfile> {
  return apiFetch<UserProfile>(`/api/profile/${userId}`, {
    method: "PATCH",
    body: JSON.stringify(updates),
  });
}

// ---------------------------------------------------------------------------
// Chat (REST)
// ---------------------------------------------------------------------------

export async function sendChatMessage(params: {
  message: string;
  session_id?: string;
  user_id?: string;
  user_profile?: Record<string, unknown>;
}): Promise<{
  session_id: string;
  message: string;
  intent?: string;
}> {
  return apiFetch("/api/chat", {
    method: "POST",
    body: JSON.stringify(params),
  });
}

export async function getChatHistory(sessionId: string): Promise<{
  session_id: string;
  messages: Array<{ role: string; content: string }>;
  profile: Record<string, unknown> | null;
}> {
  return apiFetch(`/api/chat/history/${sessionId}`);
}

export async function clearChatHistory(sessionId: string): Promise<void> {
  await apiFetch(`/api/chat/history/${sessionId}`, { method: "DELETE" });
}

// ---------------------------------------------------------------------------
// WebSocket chat
// ---------------------------------------------------------------------------

export type WsEvent =
  | { type: "typing"; status: boolean }
  | { type: "token"; content: string }
  | { type: "done"; session_id: string; full_response: string }
  | { type: "error"; message: string };

export function createChatWebSocket(
  sessionId: string,
  handlers: {
    onToken: (token: string) => void;
    onDone: (sessionId: string, fullResponse: string) => void;
    onError: (message: string) => void;
    onTyping?: (status: boolean) => void;
    onOpen?: () => void;
    onClose?: () => void;
  }
): WebSocket {
  const ws = new WebSocket(`${WS_BASE}/ws/chat/${sessionId}`);

  ws.onopen = () => {
    handlers.onOpen?.();
  };

  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data) as WsEvent;
      switch (data.type) {
        case "token":
          handlers.onToken(data.content);
          break;
        case "done":
          handlers.onDone(data.session_id, data.full_response);
          break;
        case "error":
          handlers.onError(data.message);
          break;
        case "typing":
          handlers.onTyping?.(data.status);
          break;
      }
    } catch {
      // Raw text token
      handlers.onToken(event.data);
    }
  };

  ws.onerror = () => {
    handlers.onError("WebSocket connection error");
  };

  ws.onclose = () => {
    handlers.onClose?.();
  };

  return ws;
}

export function sendWsMessage(
  ws: WebSocket,
  message: string,
  options?: {
    user_profile?: Record<string, unknown>;
    user_id?: string;
  }
): void {
  ws.send(
    JSON.stringify({
      message,
      user_profile: options?.user_profile,
      user_id: options?.user_id,
    })
  );
}
