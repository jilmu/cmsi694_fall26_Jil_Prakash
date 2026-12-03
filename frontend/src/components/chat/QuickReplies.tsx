"use client";

interface QuickRepliesProps {
  onSelect: (text: string) => void;
  lastRole?: "user" | "assistant";
}

const QUICK_REPLIES = [
  "Show requirements",
  "What documents do I need?",
  "Compare options",
  "Fee breakdown",
  "Processing timeline",
  "Am I eligible?",
];

export default function QuickReplies({ onSelect, lastRole }: QuickRepliesProps) {
  // Only show after an assistant message
  if (lastRole !== "assistant") return null;

  return (
    <div className="px-4 pb-2">
      <div className="flex flex-wrap gap-2">
        {QUICK_REPLIES.map((reply) => (
          <button
            key={reply}
            onClick={() => onSelect(reply)}
            className="px-3 py-1.5 bg-white border border-slate-200 rounded-full text-xs font-medium text-slate-600 hover:bg-slate-50 hover:border-brand-300 hover:text-brand-700 transition-colors"
          >
            {reply}
          </button>
        ))}
      </div>
    </div>
  );
}
