// Story 8: the chat UI sends descriptions and follow-ups, shows replies with clickable
// citations, carries the conversation state, and always offers the structured form.

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import AssistantChat from "@/components/assistant/AssistantChat";
import type { AssistantReply, AssistantState } from "@/lib/assistant";
import { getSessionHistory } from "@/lib/assistant";

const STATE: AssistantState = { profile: {}, asking_for: null, pending_question: null, profile_id: null, visa_type: null };

function reply(overrides: Partial<AssistantReply>): AssistantReply {
  return {
    kind: "clarify", reply: "", citations: [], match: null, asked: null, guardrail: null, verification: null,
    session_id: "s-1", request_id: "r-1", state: STATE, ...overrides,
  };
}

const CLARIFY = reply({
  kind: "clarify",
  reply: "Do you have a job offer from a U.S. employer yet?",
  asked: { field: "offer_status", label: "Job offer" },
  state: { ...STATE, profile: { intent: "work", nationality: "BR" }, asking_for: "offer_status" },
});
const MATCHED = reply({
  kind: "matched",
  reply: "Based on what you've told me, the H-1B work visa fits your plans.",
  match: { status: "matched", visa_type: "H-1B", profile_id: "p-1", reason: "You have a job offer." },
  state: { ...STATE, profile: { intent: "work" }, profile_id: "p-1", visa_type: "H-1B" },
});
const ANSWER = reply({
  kind: "answer",
  verification: { status: "verified", detail: null },
  reply: "You can generally stay up to 6 years.",
  citations: [{
    title: "Up to 6 years in total",
    source_title: "H-1B Specialty Occupations - USCIS",
    source_url: "https://www.uscis.gov/working-in-the-united-states/h-1b-specialty-occupations",
    verified_date: "2026-10-27",
  }],
  state: MATCHED.state,
});

function mockBackend(...replies: Array<AssistantReply | number | "network">) {
  const bodies: Array<{ message: string; session_id: string | null }> = [];
  const fetchMock = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
    if (String(url).includes("/api/assistant/sessions/")) return new Response("{}", { status: 404 });
    bodies.push(JSON.parse(String(init?.body)));
    const next = replies.shift();
    if (next === "network") throw new TypeError("Failed to fetch");
    if (typeof next === "number") return new Response(JSON.stringify({ detail: "boom" }), { status: next });
    return new Response(JSON.stringify(next), { status: 200, headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { bodies, fetchMock };
}

async function say(text: string) {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Your message"), text);
  await user.click(screen.getByRole("button", { name: "Send" }));
}

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

describe("chat assistant", () => {
  it("runs a description and a follow-up in one server-side session", async () => {
    const backend = mockBackend(CLARIFY, MATCHED, ANSWER);
    render(<AssistantChat />);

    await say("Brazilian engineer, want to work in the US");
    expect(await screen.findByText(CLARIFY.reply)).toBeInTheDocument();
    expect(screen.getByLabelText("Your message")).toHaveAttribute("placeholder", "Type your answer…");

    await say("yes I have an offer");
    const matchLink = await screen.findByRole("link", { name: /Your match: H-1B/ });
    expect(matchLink).toHaveAttribute("href", "/results/p-1");

    await say("how long can I stay?");
    expect(await screen.findByText(ANSWER.reply)).toBeInTheDocument();

    expect(backend.bodies.map((b) => b.message)).toEqual([
      "Brazilian engineer, want to work in the US", "yes I have an offer", "how long can I stay?",
    ]);
    expect(backend.bodies.map((b) => b.session_id)).toEqual([null, "s-1", "s-1"]);
    expect(sessionStorage.getItem("visapath_assistant_session")).toBe("s-1");
    expect(screen.getAllByTestId("user-message")).toHaveLength(3);
  });

  it("lists other visas with their sources when the user asks for alternatives", async () => {
    const SUGGESTED = reply({
      kind: "suggestions",
      reply: "Here are other visas you could look into:\n- TN, TN USMCA professionals: Only for citizens of Canada and Mexico.",
      suggestions: [{
        code: "TN", name: "TN USMCA professionals", category: "work", why: "Only for citizens of Canada and Mexico.",
        condition: "if the job qualifies", source_url: "https://www.uscis.gov/tn", source_title: "TN USMCA Professionals - USCIS",
        full_checklist: false,
      }],
      citations: [{ title: "TN USMCA professionals", source_title: "TN USMCA Professionals - USCIS", source_url: "https://www.uscis.gov/tn", verified_date: "2026-12-11" }],
      state: { ...MATCHED.state, excluded_visas: ["H-1B"] },
    });
    mockBackend(SUGGESTED);
    render(<AssistantChat />);
    await say("i cannot be on h1b");
    const message = (await screen.findAllByTestId("assistant-message")).at(-1)!;
    expect(message).toHaveAttribute("data-kind", "suggestions");
    expect(message).toHaveTextContent("Here are other visas you could look into");
    expect(within(message).getByTestId("all-visas-link")).toHaveAttribute("href", "/visas");
    expect(within(within(message).getByTestId("citations")).getByRole("link", { name: /TN USMCA Professionals - USCIS/ }))
      .toHaveAttribute("href", "https://www.uscis.gov/tn");
  });

  it("shows clickable citations under each answer", async () => {
    mockBackend(ANSWER);
    render(<AssistantChat />);
    await say("how long can I stay on an H-1B?");
    const message = (await screen.findAllByTestId("assistant-message")).at(-1)!;
    const link = within(within(message).getByTestId("citations")).getByRole("link", { name: /H-1B Specialty Occupations - USCIS/ });
    expect(within(message).getByTestId("citation-sections")).toHaveTextContent("Up to 6 years in total");
    expect(link).toHaveAttribute("href", ANSWER.citations[0].source_url);
    expect(link).toHaveAttribute("target", "_blank");
    expect(message).toHaveTextContent("Last verified Oct 27, 2026");
  });

  it("lets the user switch back to the structured form at any time", async () => {
    mockBackend(reply({ kind: "use_form", reply: "Sorry, I couldn't quite understand that." }));
    render(<AssistantChat />);
    expect(screen.getByRole("link", { name: /Use the form instead/ })).toHaveAttribute("href", "/intake");
    await say("asdfgh");
    expect(await screen.findByRole("link", { name: /step-by-step form/ })).toHaveAttribute("href", "/intake");
  });

  it("marks declined replies", async () => {
    mockBackend(reply({ kind: "declined", guardrail: "approval_odds", reply: "I can't predict whether a visa will be approved." }));
    render(<AssistantChat />);
    await say("what are my odds?");
    const message = await screen.findByText(/can't predict/);
    expect(message.closest("[data-kind]")).toHaveAttribute("data-kind", "declined");
    expect(screen.getByText("Outside what I can help with")).toBeInTheDocument();
  });

  it("shows an error with retry, and the retry resends the message", async () => {
    const backend = mockBackend("network", ANSWER);
    render(<AssistantChat />);
    await say("how long can I stay?");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Could not reach the server");
    await userEvent.setup().click(within(alert).getByRole("button", { name: "Try again" }));
    expect(await screen.findByText(ANSWER.reply)).toBeInTheDocument();
    expect(backend.bodies.map((b) => b.message)).toEqual(["how long can I stay?", "how long can I stay?"]);
    expect(screen.getAllByTestId("user-message")).toHaveLength(1);
  });

  it("sends a starter suggestion with one click", async () => {
    const backend = mockBackend(CLARIFY);
    render(<AssistantChat />);
    await userEvent.setup().click(screen.getByRole("button", { name: /Brazilian software engineer/ }));
    await screen.findByText(CLARIFY.reply);
    expect(backend.bodies[0].message).toMatch(/Brazilian software engineer/);
  });

  it("auto-sends the home page query", async () => {
    const backend = mockBackend(ANSWER);
    render(<AssistantChat initialMessage="H-1B stay length" />);
    await screen.findByText(ANSWER.reply);
    expect(backend.bodies).toHaveLength(1);
    expect(backend.bodies[0].message).toBe("H-1B stay length");
  });

  it("start over clears the conversation and state", async () => {
    const backend = mockBackend(MATCHED, CLARIFY);
    render(<AssistantChat />);
    await say("...");
    await screen.findByText(MATCHED.reply);
    await userEvent.setup().click(screen.getByRole("button", { name: /Start over/ }));
    expect(screen.queryByText(MATCHED.reply)).not.toBeInTheDocument();
    await say("new");
    await waitFor(() => expect(backend.bodies).toHaveLength(2));
    expect(backend.bodies[1].session_id).toBeNull();
  });

  it("shows the disclaimer", () => {
    mockBackend();
    render(<AssistantChat />);
    expect(screen.getByTestId("disclaimer")).toHaveTextContent("Not legal advice");
  });
});

describe("sessions and verification (Sprint 5)", () => {
  it("restores the conversation after a reload", async () => {
    sessionStorage.setItem("visapath_assistant_session", "s-9");
    vi.stubGlobal("fetch", vi.fn(async (url: RequestInfo | URL) => {
      expect(String(url)).toContain("/api/assistant/sessions/s-9");
      return new Response(JSON.stringify({
        session_id: "s-9", state: MATCHED.state,
        messages: [{ role: "user", content: "earlier question", reply: null }, { role: "assistant", content: ANSWER.reply, reply: ANSWER }],
      }), { status: 200, headers: { "Content-Type": "application/json" } });
    }));
    render(<AssistantChat />);
    expect(await screen.findByText("earlier question")).toBeInTheDocument();
    expect(screen.getByText(ANSWER.reply)).toBeInTheDocument();
  });

  it("forgets an unknown saved session", async () => {
    sessionStorage.setItem("visapath_assistant_session", "gone");
    vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 404 })));
    expect(await getSessionHistory("gone")).toBeNull();
    render(<AssistantChat />);
    await screen.findByText(/Tell me where you're from/);
    expect(sessionStorage.getItem("visapath_assistant_session")).toBeNull();
  });

  it.each([
    ["verified", "Checked against the sources"],
    ["regenerated", "Rewritten after a fact-check"],
  ] as const)("shows the %s badge", async (status, label) => {
    mockBackend({ ...ANSWER, verification: { status, detail: null } });
    render(<AssistantChat />);
    await say("q");
    expect(await screen.findByTestId("verification")).toHaveTextContent(label);
  });

  it("shows the unverified fallback with official links and no answer text", async () => {
    mockBackend(reply({
      kind: "unverified",
      reply: "I couldn't verify an answer to that against the official sources, so I'd rather not guess.",
      citations: ANSWER.citations,
      verification: { status: "unverified", detail: "verification failed twice" },
    }));
    render(<AssistantChat />);
    await say("q");
    const message = (await screen.findAllByTestId("assistant-message")).at(-1)!;
    expect(message).toHaveAttribute("data-kind", "unverified");
    expect(within(message).getByText("Couldn't verify an answer")).toBeInTheDocument();
    expect(within(message).getByText("Official pages to check")).toBeInTheDocument();
    expect(within(message).getByRole("link", { name: /H-1B Specialty Occupations/ })).toHaveAttribute("href", ANSWER.citations[0].source_url);
    expect(within(message).queryByTestId("verification")).not.toBeInTheDocument();
  });
});

describe("restoring when the server is unreachable", () => {
  it("keeps the saved conversation and says so", async () => {
    sessionStorage.setItem("visapath_assistant_session", "s-7");
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    render(<AssistantChat />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't load your earlier conversation");
    expect(sessionStorage.getItem("visapath_assistant_session")).toBe("s-7");
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });
});

describe("easier chat (post-Sprint 5)", () => {
  it("offers one-tap answers to a fixed-choice question and sends the one tapped", async () => {
    const { bodies } = mockBackend(CLARIFY, MATCHED);
    render(<AssistantChat />);
    await say("I want to work in the US");
    const chips = await screen.findByTestId("quick-replies");
    await userEvent.setup().click(within(chips).getByRole("button", { name: "I have a job offer" }));
    await waitFor(() => expect(bodies.at(-1)?.message).toBe("I have a job offer"));
  });

  it("suggests follow-up questions about the matched visa", async () => {
    mockBackend(MATCHED);
    render(<AssistantChat />);
    await say("I'm a software engineer with an offer");
    const chips = await screen.findByTestId("quick-replies");
    expect(within(chips).getByRole("button", { name: "Can my spouse work?" })).toBeInTheDocument();
    expect(within(chips).getByRole("button", { name: "What other visas could fit me?" })).toBeInTheDocument();
  });

  it("groups sources by page and hides all but three behind a toggle", async () => {
    const pages = ["a", "b", "c", "d", "e"].map((p) => ({ title: `Section of ${p}`, source_title: `Page ${p}`, source_url: `https://www.uscis.gov/${p}`, verified_date: "2026-12-11" }));
    mockBackend(reply({ ...ANSWER, citations: [...pages, { ...pages[0], title: "Another section of a" }] }));
    render(<AssistantChat />);
    await say("question");
    const citations = await screen.findByTestId("citations");
    expect(within(citations).getAllByRole("link")).toHaveLength(3);
    expect(within(citations).getAllByTestId("citation-sections")[0]).toHaveTextContent("Section of a · Another section of a");
    await userEvent.setup().click(screen.getByRole("button", { name: "Show 2 more sources" }));
    expect(within(screen.getByTestId("citations")).getAllByRole("link")).toHaveLength(5);
  });

  it("sends not-helpful feedback with an optional comment for that reply", async () => {
    const { fetchMock } = mockBackend(ANSWER);
    render(<AssistantChat />);
    await say("how long can I stay?");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Not helpful" }));
    await user.type(screen.getByLabelText(/What was wrong or missing/), "Missing the extension rules");
    await user.click(screen.getByRole("button", { name: "Send feedback" }));
    expect(await screen.findByText("Thanks for the feedback.")).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/api/assistant/feedback"));
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ session_id: "s-1", request_id: "r-1", helpful: false, comment: "Missing the extension rules" });
  });
});
