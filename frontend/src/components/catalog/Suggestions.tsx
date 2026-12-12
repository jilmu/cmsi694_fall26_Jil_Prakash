import Link from "next/link";
import { Compass, ExternalLink } from "lucide-react";
import type { Suggestion } from "@/lib/catalog";

/** "Other visas to look into": pointers from the visa catalog, each with the condition it depends on. */
export default function Suggestions({ suggestions, title = "Other visas to look into" }: { suggestions: Suggestion[]; title?: string }) {
  if (!suggestions.length) return null;
  return (
    <section data-testid="suggestions" className="mt-8 rounded-2xl border border-slate-200 bg-white p-6">
      <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
        <Compass className="w-5 h-5 text-brand-600" /> {title}
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        These aren&apos;t matches. Each one depends on the condition shown, so check its official page.
      </p>
      <ul className="mt-4 grid gap-3 sm:grid-cols-2">
        {suggestions.map((s) => (
          <li key={s.code} className="rounded-xl border border-slate-200 p-4" data-testid="suggestion">
            <p className="text-base font-bold text-slate-900">{s.code}</p>
            <p className="text-sm text-slate-700">{s.name}</p>
            <p className="mt-2 text-sm text-slate-600">{s.why}</p>
            {s.condition && <p className="mt-1 text-xs font-medium text-amber-700">Only {s.condition}.</p>}
            <a
              href={s.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:text-brand-700"
            >
              <ExternalLink className="w-3.5 h-3.5" /> {s.source_title}
            </a>
          </li>
        ))}
      </ul>
      <Link href="/visas" className="mt-4 inline-block text-sm font-semibold text-brand-600 hover:text-brand-700">
        See every U.S. visa →
      </Link>
    </section>
  );
}
