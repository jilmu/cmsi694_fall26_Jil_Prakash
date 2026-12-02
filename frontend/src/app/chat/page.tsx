"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import AssistantChat from "@/components/assistant/AssistantChat";

// Sprint 4 assistant. /chat?q=... (from the home page search) sends q as the first message.
export default function ChatPage() {
  return (
    <Suspense fallback={null}>
      <ChatWithQuery />
    </Suspense>
  );
}

function ChatWithQuery() {
  const q = useSearchParams().get("q")?.trim();
  return <AssistantChat initialMessage={q || undefined} />;
}
