"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { AlertTriangle, Briefcase, ClipboardList, Compass, GraduationCap, Loader2, RotateCcw, Send } from "lucide-react";
import Disclaimer from "@/components/results/Disclaimer";
import AssistantMessage from "@/components/assistant/AssistantMessage";
import {
  AssistantError,
  EMPTY_STATE,
  MESSAGE_MAX_LENGTH,
  getSessionHistory,
  loadSessionId,
  saveSessionId,
  quickReplies,
  sendAssistantMessage,
  type AssistantReply,
  type AssistantState,
} from "@/lib/assistant";

type Message =
  | { role: "user"; text: string }
  | { role: "assistant"; reply: AssistantReply };

const STARTERS = [
  { icon: GraduationCap, label: "Study", text: "I'm from India and got into Arizona State for a master's in data science." },
  { icon: Briefcase, label: "Work", text: "I'm a Brazilian software engineer and Google just offered me a job in California." },
  { icon: Compass, label: "Other visas", text: "I'm a Canadian nurse with a U.S. job offer, but they can't sponsor an H-1B." },
  { icon: Compass, label: "Not sure yet", text: "I want to work in the US but I don't have a job offer yet." },
];

export default function AssistantChat({ initialMessage }: { initialMessage?: string }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [state, setState] = useState<AssistantState>(EMPTY_STATE);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [restoring, setRestoring] = useState(!initialMessage);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<{ text: string; retry: string } | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const sentInitial = useRef(false);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  // Pick the conversation back up after a reload (one conversation per tab).
  useEffect(() => {
    if (initialMessage) return; // a new question from the home page starts fresh
    const saved = loadSessionId();
    if (!saved) {
      setRestoring(false);
      return;
    }
    getSessionHistory(saved).then((history) => {
      if (history) {
        setSessionId(history.session_id);
        setState(history.state);
        setMessages(
          history.messages.map((m) =>
            m.role === "assistant" && m.reply ? { role: "assistant" as const, reply: m.reply } : { role: "user" as const, text: m.content }
          )
        );
      } else {
        saveSessionId(null);
      }
      setRestoring(false);
    }).catch(() => {
      // Server unreachable (e.g. waking up): keep the saved session for the next attempt.
      setSessionId(saved);
      setError({ text: "Couldn't load your earlier conversation. The server may be starting up - reload the page in a minute.", retry: "" });
      setRestoring(false);
    });
  }, [initialMessage]);

  async function send(text: string) {
    const message = text.trim();
    if (!message || sending) return;
    setError(null);
    setInput("");
    setMessages((m) => [...m, { role: "user", text: message }]);
    setSending(true);
    try {
      const reply = await sendAssistantMessage(message, sessionId);
      setState(reply.state);
      if (reply.session_id) {
        setSessionId(reply.session_id);
        saveSessionId(reply.session_id);
      }
      setMessages((m) => [...m, { role: "assistant", reply }]);
    } catch (err) {
      setError({
        text: err instanceof AssistantError ? err.message : "Something went wrong. Please try again.",
        retry: message,
      });
      setMessages((m) => m.slice(0, -1)); // the retry button re-sends it
    } finally {
      setSending(false);
    }
  }

  useEffect(() => {
    if (initialMessage && !sentInitial.current) {
      sentInitial.current = true;
      send(initialMessage);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialMessage]);

  const last = messages[messages.length - 1];
  const alreadyAsked = new Set(messages.flatMap((m) => (m.role === "user" ? [m.text] : [])));
  const chips = last?.role === "assistant" ? quickReplies(last.reply).filter((q) => !alreadyAsked.has(q)) : [];

  function startOver() {
    setMessages([]);
    setState(EMPTY_STATE);
    setSessionId(null);
    saveSessionId(null);
    setError(null);
    setInput("");
  }

  return (
    <div className="max-w-3xl mx-auto px-4 py-6 sm:py-8 flex flex-col min-h-[calc(100vh-4rem)]">
      <header className="flex flex-wrap items-start justify-between gap-3 mb-6">
        <div className="min-w-0">
          <h1 className="text-2xl sm:text-3xl font-bold text-slate-900">Visa assistant</h1>
          <p className="text-sm text-slate-600 mt-1">
            Describe your situation in your own words. Answers come only from official U.S. government sources.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {messages.length > 0 && (
            <button onClick={startOver} className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100">
              <RotateCcw className="w-4 h-4" /> Start over
            </button>
          )}
          <Link
            href="/intake"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <ClipboardList className="w-4 h-4" /> Use the form instead
          </Link>
        </div>
      </header>

      <div className="flex-1 space-y-4" aria-live="polite" data-testid="conversation">
        {restoring && (
          <div role="status" className="flex items-center gap-2 text-sm text-slate-500">
            <Loader2 className="w-4 h-4 animate-spin" /> Loading your conversation…
          </div>
        )}

        {messages.length === 0 && !sending && !restoring && (
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <p className="text-sm font-semibold text-slate-900">Tell me where you&apos;re from and what you want to do in the U.S.</p>
            <p className="mt-1 text-sm text-slate-600">I&apos;ll match you to a visa, show its official checklist, and answer follow-up questions. Or tap an example:</p>
            <div className="mt-4 grid gap-2 sm:grid-cols-2">
              {STARTERS.map((s) => (
                <button
                  key={s.text}
                  onClick={() => send(s.text)}
                  className="group flex flex-col gap-1 rounded-xl border border-slate-200 p-3 text-left text-sm text-slate-700 transition-colors hover:border-brand-300 hover:bg-brand-50"
                >
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-brand-600">
                    <s.icon className="w-3.5 h-3.5" /> {s.label}
                  </span>
                  {s.text}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, i) =>
          m.role === "user" ? (
            <div key={i} className="flex justify-end">
              <p className="max-w-[85%] rounded-2xl rounded-tr-sm bg-brand-600 px-4 py-2.5 text-sm text-white shadow-sm whitespace-pre-wrap break-words" data-testid="user-message">
                {m.text}
              </p>
            </div>
          ) : (
            <AssistantMessage key={i} reply={m.reply} />
          )
        )}

        {!sending && chips.length > 0 && (
          <div className="flex flex-wrap gap-2 sm:pl-9" data-testid="quick-replies" aria-label="Suggested replies">
            {chips.map((q) => (
              <button
                key={q}
                onClick={() => send(q)}
                className="rounded-full border border-brand-200 bg-white px-3 py-1.5 text-sm font-medium text-brand-700 shadow-sm transition-colors hover:bg-brand-50"
              >
                {q}
              </button>
            ))}
          </div>
        )}

        {sending && (
          <div role="status" className="flex items-center gap-2 text-sm text-slate-500 sm:pl-9">
            <Loader2 className="w-4 h-4 animate-spin" /> Checking the official sources…
          </div>
        )}

        {error && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            <p className="flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 flex-none mt-0.5" /> {error.text}
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              {error.retry && (
                <button onClick={() => send(error.retry)} className="rounded-lg bg-red-600 px-3 py-1.5 font-semibold text-white hover:bg-red-700">
                  Try again
                </button>
              )}
              <Link href="/intake" className="rounded-lg border border-red-200 bg-white px-3 py-1.5 font-semibold text-red-700 hover:bg-red-50">
                Use the form
              </Link>
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          send(input);
        }}
        className="sticky bottom-0 mt-6 bg-slate-50/90 backdrop-blur pt-2 pb-3"
      >
        <div className="flex items-end gap-2 rounded-2xl border border-slate-300 bg-white p-2 focus-within:ring-2 focus-within:ring-brand-200">
          <label htmlFor="assistant-input" className="sr-only">
            Your message
          </label>
          <textarea
            id="assistant-input"
            rows={2}
            value={input}
            maxLength={MESSAGE_MAX_LENGTH}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send(input);
              }
            }}
            placeholder={state.asking_for ? "Type your answer…" : "Describe your situation or ask a question…"}
            className="flex-1 resize-none bg-transparent px-2 py-1.5 text-sm text-slate-900 focus:outline-none"
          />
          <button
            type="submit"
            disabled={sending || !input.trim()}
            aria-label="Send"
            className="flex-none rounded-xl bg-brand-600 p-2.5 text-white hover:bg-brand-700 disabled:opacity-50"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
      </form>

      <Disclaimer />
    </div>
  );
}
