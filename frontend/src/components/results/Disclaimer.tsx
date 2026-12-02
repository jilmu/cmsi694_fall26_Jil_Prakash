import { Scale } from "lucide-react";

/** Not-legal-advice notice. Rendered on every results page state. */
export default function Disclaimer() {
  return (
    <aside
      role="note"
      aria-label="Disclaimer"
      data-testid="disclaimer"
      className="mt-10 flex gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600"
    >
      <Scale className="w-4 h-4 flex-none text-slate-400 mt-0.5" />
      <p>
        <strong className="font-semibold text-slate-700">Not legal advice.</strong> VisaPath gives general
        information from official U.S. government sources and may not reflect your situation or the latest
        rule changes. Always confirm with the linked official pages, and talk to an immigration attorney or
        the U.S. Embassy or Consulate before making decisions.
      </p>
    </aside>
  );
}
