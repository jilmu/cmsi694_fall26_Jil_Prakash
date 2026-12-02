"use client";

import { useEffect, useRef, useState } from "react";
import { Send, AlertCircle } from "lucide-react";
import MessageBubble from "./MessageBubble";
import QuickReplies from "./QuickReplies";
import { createChatWebSocket, sendWsMessage } from "@/lib/api";
import type { ChatMessage } from "@/lib/types";

interface ChatWindowProps {
  sessionId: string;
  initialQuery?: string;
  messages: ChatMessage[];
  onMessageAdded: (message: ChatMessage) => void;
}

const WELCOME_MESSAGE: ChatMessage = {
  id: "welcome",
  role: "assistant",
  content: `Hello! I'm your AI visa advisor, powered by real-time data scraped nightly from official government immigration websites.

I can help you with:
- **Finding the right visa** for your situation
- **Eligibility checks** — do you qualify?
- **Document checklists** for your application
- **Processing times** and step-by-step timelines
- **Fee breakdowns** in your currency
- **Comparing visa options** side by side
- **Analyzing rejection letters** and planning a stronger reapplication

Everything I tell you comes directly from my database of official government data — never from my training knowledge. What would you like to know?`,
  timestamp: new Date(),
};

export default function ChatWindow({
  sessionId,
  initialQuery,
  messages,
  onMessageAdded,
}: ChatWindowProps) {
  const [inputValue, setInputValue] = useState(initialQuery || "");
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamingContent, setStreamingContent] = useState("");
  const [wsConnected, setWsConnected] = useState(false);
  const [wsError, setWsError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const hasInitialized = useRef(false);

  const allMessages: ChatMessage[] = messages.length === 0
    ? [WELCOME_MESSAGE]
    : messages;

  // Scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [allMessages, streamingContent]);

  // Connect WebSocket
  useEffect(() => {
    connectWebSocket();
    return () => {
      wsRef.current?.close();
    };
  }, [sessionId]);

  // Send initial query if provided
  useEffect(() => {
    if (initialQuery && wsConnected && !hasInitialized.current) {
      hasInitialized.current = true;
      setTimeout(() => sendMessage(initialQuery), 500);
    }
  }, [initialQuery, wsConnected]);

  function connectWebSocket() {
    if (wsRef.current?.readyState === WebSocket.OPEN) return;

    wsRef.current = createChatWebSocket(sessionId, {
      onOpen: () => {
        setWsConnected(true);
        setWsError(null);
      },
      onToken: (token) => {
        setStreamingContent((prev) => prev + token);
      },
      onDone: (sid, fullResponse) => {
        const assistantMessage: ChatMessage = {
          id: `msg_${Date.now()}`,
          role: "assistant",
          content: fullResponse,
          timestamp: new Date(),
        };
        onMessageAdded(assistantMessage);
        setStreamingContent("");
        setIsStreaming(false);
      },
      onError: (error) => {
        setWsError(error);
        setIsStreaming(false);
        setStreamingContent("");
      },
      onClose: () => {
        setWsConnected(false);
        // Attempt reconnection after 3 seconds
        setTimeout(connectWebSocket, 3000);
      },
    });
  }

  function sendMessage(text?: string) {
    const messageText = text || inputValue.trim();
    if (!messageText || isStreaming) return;

    const userMessage: ChatMessage = {
      id: `msg_${Date.now()}`,
      role: "user",
      content: messageText,
      timestamp: new Date(),
    };

    onMessageAdded(userMessage);
    setInputValue("");
    setIsStreaming(true);
    setStreamingContent("");

    if (wsRef.current?.readyState === WebSocket.OPEN) {
      sendWsMessage(wsRef.current, messageText);
    } else {
      // Fallback to REST API
      sendViaRest(messageText);
    }
  }

  async function sendViaRest(text: string) {
    try {
      const { sendChatMessage } = await import("@/lib/api");
      const result = await sendChatMessage({ message: text, session_id: sessionId });

      const assistantMessage: ChatMessage = {
        id: `msg_${Date.now()}`,
        role: "assistant",
        content: result.message,
        timestamp: new Date(),
      };
      onMessageAdded(assistantMessage);
    } catch (err) {
      const errorMsg: ChatMessage = {
        id: `msg_${Date.now()}`,
        role: "assistant",
        content: "I'm sorry, I couldn't process your request. Please try again.",
        timestamp: new Date(),
      };
      onMessageAdded(errorMsg);
    } finally {
      setIsStreaming(false);
      setStreamingContent("");
    }
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  }

  function handleQuickReply(text: string) {
    setInputValue(text);
    inputRef.current?.focus();
  }

  return (
    <div className="flex flex-col h-full">
      {/* Connection status */}
      {!wsConnected && !wsError && (
        <div className="bg-yellow-50 border-b border-yellow-200 px-4 py-2 flex items-center gap-2 text-sm text-yellow-700">
          <div className="w-2 h-2 bg-yellow-400 rounded-full animate-pulse" />
          Connecting to AI advisor...
        </div>
      )}

      {wsError && (
        <div className="bg-red-50 border-b border-red-200 px-4 py-2 flex items-center gap-2 text-sm text-red-700">
          <AlertCircle className="w-4 h-4" />
          {wsError} — Using REST fallback.
        </div>
      )}

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-6 space-y-4">
        {allMessages.map((message) => (
          <MessageBubble key={message.id} message={message} />
        ))}

        {/* Streaming message */}
        {isStreaming && (
          <div>
            {streamingContent ? (
              <MessageBubble
                message={{
                  id: "streaming",
                  role: "assistant",
                  content: streamingContent,
                  timestamp: new Date(),
                }}
                isStreaming
              />
            ) : (
              <div className="flex items-center gap-2">
                <div className="w-8 h-8 bg-brand-600 rounded-full flex items-center justify-center flex-shrink-0">
                  <span className="text-white text-xs font-bold">AI</span>
                </div>
                <div className="bg-white border border-slate-200 rounded-2xl px-4 py-3 flex items-center gap-1.5">
                  <div className="typing-dot" style={{ animationDelay: "0ms" }} />
                  <div className="typing-dot" style={{ animationDelay: "150ms" }} />
                  <div className="typing-dot" style={{ animationDelay: "300ms" }} />
                </div>
              </div>
            )}
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Quick replies */}
      {!isStreaming && allMessages.length > 0 && (
        <QuickReplies
          onSelect={handleQuickReply}
          lastRole={allMessages[allMessages.length - 1]?.role}
        />
      )}

      {/* Input bar */}
      <div className="border-t border-slate-200 bg-white px-4 py-4">
        <div className="flex items-end gap-3 bg-white border border-slate-200 rounded-2xl px-4 py-3 shadow-sm focus-within:ring-2 focus-within:ring-brand-500 focus-within:border-transparent transition-shadow">
          <textarea
            ref={inputRef}
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask about visa requirements, fees, eligibility..."
            className="flex-1 resize-none bg-transparent outline-none text-slate-900 placeholder:text-slate-400 text-sm max-h-32 min-h-[1.5rem] leading-relaxed"
            rows={1}
            disabled={isStreaming}
          />
          <button
            onClick={() => sendMessage()}
            disabled={!inputValue.trim() || isStreaming}
            className="w-8 h-8 bg-brand-600 hover:bg-brand-700 disabled:bg-slate-200 text-white disabled:text-slate-400 rounded-lg flex items-center justify-center flex-shrink-0 transition-colors"
          >
            <Send className="w-4 h-4" />
          </button>
        </div>
        <p className="text-xs text-slate-400 text-center mt-2">
          AI answers from official government data only. Not legal advice.
        </p>
      </div>
    </div>
  );
}
