"use client";

import { useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  BadgeCheck,
  ChevronDown,
  ClipboardList,
  Compass,
  ExternalLink,
  ShieldAlert,
  ShieldCheck,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import { formatDate } from "@/lib/requirements";
import { groupCitations, sendFeedback, type AssistantReply } from "@/lib/assistant";

const VERIFICATION_LABELS: Record<string, string> = {
  verified: "Checked against the sources",
  regenerated: "Rewritten after a fact-check, then checked against the sources",
  quoted: "Quoted directly from the sources",
};

const SOURCES_SHOWN = 3;

export default function AssistantMessage({ reply }: { reply: AssistantReply }) {
  const declined = reply.kind === "declined";
  const unverified = reply.kind === "unverified";
  return (
    <div className="flex gap-2.5" data-testid="assistant-message" data-kind={reply.kind}>
      <div aria-hidden className="mt-1 hidden sm:flex h-7 w-7 flex-none items-center justify-center rounded-full bg-brand-600 text-[10px] font-bold text-white">
        VP
      </div>
      <div
        className={`min-w-0 max-w-[92%] rounded-2xl rounded-tl-sm border px-4 py-3 text-sm shadow-sm ${
          declined || unverified ? "border-amber-200 bg-amber-50" : "border-slate-200 bg-white"
        }`}
      >
        {unverified && (
          <p className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-amber-800">
            <ShieldAlert className="w-3.5 h-3.5" /> Couldn&apos;t verify an answer
          </p>
        )}
        {declined && (
          <p className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-amber-800">
            <ShieldAlert className="w-3.5 h-3.5" /> Outside what I can help with
          </p>
        )}
        <p className="whitespace-pre-wrap leading-relaxed text-slate-800">{reply.reply}</p>

        {reply.match?.visa_type && (
          <Link
            href={`/results/${reply.match.profile_id}`}
            className="mt-3 flex items-center gap-2 rounded-xl border border-green-200 bg-green-50 px-3 py-2.5 font-medium text-green-800 hover:bg-green-100"
          >
            <BadgeCheck className="w-5 h-5 flex-none" />
            <span className="flex-1">Your match: {reply.match.visa_type}. See the full checklist</span>
            <ArrowRight className="w-4 h-4 flex-none" />
          </Link>
        )}

        {(reply.suggestions?.length ?? 0) > 0 && (
          <Link
            href="/visas"
            data-testid="all-visas-link"
            className="mt-3 inline-flex items-center gap-1.5 font-semibold text-brand-600 hover:text-brand-700"
          >
            <Compass className="w-4 h-4" /> See every U.S. visa
          </Link>
        )}

        {reply.kind === "use_form" && (
          <Link href="/intake" className="mt-3 inline-flex items-center gap-1.5 font-semibold text-brand-600 hover:text-brand-700">
            <ClipboardList className="w-4 h-4" /> Go to the step-by-step form
          </Link>
        )}

        {reply.verification && VERIFICATION_LABELS[reply.verification.status] && (
          <p className="mt-2 flex items-center gap-1.5 text-xs font-medium text-green-700" data-testid="verification">
            <ShieldCheck className="w-3.5 h-3.5" /> {VERIFICATION_LABELS[reply.verification.status]}
          </p>
        )}

        {reply.citations.length > 0 && <Sources reply={reply} heading={unverified ? "Official pages to check" : "Sources"} />}

        {reply.session_id && reply.request_id && !declined && reply.kind !== "use_form" && reply.kind !== "clarify" && (
          <Feedback sessionId={reply.session_id} requestId={reply.request_id} />
        )}
      </div>
    </div>
  );
}

function Sources({ reply, heading }: { reply: AssistantReply; heading: string }) {
  const groups = groupCitations(reply.citations);
  const [showAll, setShowAll] = useState(false);
  const shown = showAll ? groups : groups.slice(0, SOURCES_SHOWN);
  return (
    <div className="mt-3 border-t border-slate-100 pt-2">
      <p className="mb-1 text-xs font-semibold text-slate-500">{heading}</p>
      <ol className="space-y-1.5" data-testid="citations">
        {shown.map((g) => (
          <li key={g.source_url} className="text-xs text-slate-500">
            <a
              href={g.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-start gap-1 font-medium text-brand-600 hover:text-brand-700 break-words"
            >
              <ExternalLink className="w-3.5 h-3.5 flex-none mt-px" />
              <span>{g.source_title}</span>
            </a>
            <span className="ml-1">· Last verified {formatDate(g.verified_date)}</span>
            <p className="ml-[1.125rem] text-slate-500" data-testid="citation-sections">
              {g.sections.join(" · ")}
            </p>
          </li>
        ))}
      </ol>
      {groups.length > SOURCES_SHOWN && (
        <button
          type="button"
          onClick={() => setShowAll((v) => !v)}
          className="mt-1.5 inline-flex items-center gap-1 text-xs font-semibold text-slate-600 hover:text-slate-900"
        >
          <ChevronDown className={`w-3.5 h-3.5 transition-transform ${showAll ? "rotate-180" : ""}`} />
          {showAll ? "Show fewer sources" : `Show ${groups.length - SOURCES_SHOWN} more source${groups.length - SOURCES_SHOWN === 1 ? "" : "s"}`}
        </button>
      )}
    </div>
  );
}

function Feedback({ sessionId, requestId }: { sessionId: string; requestId: string }) {
  const [state, setState] = useState<"idle" | "up" | "down" | "sent">("idle");
  const [comment, setComment] = useState("");

  if (state === "sent" || state === "up") {
    return <p className="mt-3 text-xs text-slate-500" role="status">Thanks for the feedback.</p>;
  }
  return (
    <div className="mt-3 border-t border-slate-100 pt-2" data-testid="feedback">
      {state === "idle" ? (
        <div className="flex items-center gap-1 text-xs text-slate-500">
          <span className="mr-1">Was this helpful?</span>
          <button
            type="button"
            aria-label="Helpful"
            onClick={() => {
              setState("up");
              sendFeedback(sessionId, requestId, true);
            }}
            className="rounded-md p-1.5 hover:bg-slate-100 hover:text-green-700"
          >
            <ThumbsUp className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            aria-label="Not helpful"
            onClick={() => setState("down")}
            className="rounded-md p-1.5 hover:bg-slate-100 hover:text-red-700"
          >
            <ThumbsDown className="w-3.5 h-3.5" />
          </button>
        </div>
      ) : (
        <form
          className="flex flex-col gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            setState("sent");
            sendFeedback(sessionId, requestId, false, comment.trim());
          }}
        >
          <label htmlFor={`fb-${requestId}`} className="text-xs font-medium text-slate-600">
            What was wrong or missing? (optional, please don&apos;t include personal details)
          </label>
          <textarea
            id={`fb-${requestId}`}
            rows={2}
            maxLength={500}
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            className="w-full resize-none rounded-lg border border-slate-300 px-2 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-brand-200"
          />
          <button type="submit" className="self-start rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-900">
            Send feedback
          </button>
        </form>
      )}
    </div>
  );
}
