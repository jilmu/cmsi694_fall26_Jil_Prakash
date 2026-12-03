"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { ChatMessage } from "@/lib/types";
import VisaCard from "./VisaCard";

interface MessageBubbleProps {
  message: ChatMessage;
  isStreaming?: boolean;
}

function formatTime(date: Date): string {
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export default function MessageBubble({ message, isStreaming }: MessageBubbleProps) {
  const isUser = message.role === "user";

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[80%]">
          <div className="bg-brand-600 text-white rounded-2xl rounded-tr-sm px-4 py-3">
            <p className="text-sm leading-relaxed whitespace-pre-wrap">{message.content}</p>
          </div>
          <p className="text-xs text-slate-400 text-right mt-1">
            {formatTime(message.timestamp)}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex items-start gap-3">
      {/* Avatar */}
      <div className="w-8 h-8 bg-brand-600 rounded-full flex items-center justify-center flex-shrink-0 mt-0.5">
        <span className="text-white text-xs font-bold">AI</span>
      </div>

      <div className="flex-1 min-w-0">
        <div
          className={`bg-white border border-slate-200 rounded-2xl rounded-tl-sm px-4 py-3 ${
            isStreaming ? "cursor-blink" : ""
          }`}
        >
          <div className="prose-chat text-slate-900 text-sm">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {message.content}
            </ReactMarkdown>
          </div>
        </div>

        {/* Visa cards if present */}
        {message.metadata?.visa_results && message.metadata.visa_results.length > 0 && (
          <div className="mt-3 space-y-2">
            {message.metadata.visa_results.slice(0, 3).map((visa) => (
              <VisaCard key={visa.id} visa={visa} />
            ))}
          </div>
        )}

        {/* Sources */}
        {message.metadata?.sources && message.metadata.sources.length > 0 && (
          <div className="mt-2">
            <p className="text-xs text-slate-400 mb-1">Sources:</p>
            <div className="flex flex-wrap gap-2">
              {message.metadata.sources.map((source, i) => (
                <a
                  key={i}
                  href={source}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-xs text-brand-600 hover:text-brand-700 underline"
                >
                  {new URL(source).hostname}
                </a>
              ))}
            </div>
          </div>
        )}

        {!isStreaming && (
          <p className="text-xs text-slate-400 mt-1">
            {formatTime(message.timestamp)}
          </p>
        )}
      </div>
    </div>
  );
}
