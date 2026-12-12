"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, ExternalLink, Loader2 } from "lucide-react";
import Disclaimer from "@/components/results/Disclaimer";
import { getCatalog, type CatalogEntry } from "@/lib/catalog";
import { RequirementsError, formatDate, getRequirements, type VisaRequirements } from "@/lib/requirements";

interface Source {
  url: string;
  title: string;
  visas: Set<string>;
  entries: number;
  lastVerified: string;
}

function collectSources(sets: VisaRequirements[], catalog: CatalogEntry[] = []): Source[] {
  const byUrl = new Map<string, Source>();
  for (const e of catalog) {
    if (e.full_checklist) continue; // F-1 and H-1B sources come from their checklists below
    const s = byUrl.get(e.source_url) ?? {
      url: e.source_url, title: e.source_title, visas: new Set<string>(), entries: 0, lastVerified: e.verified_date,
    };
    s.visas.add(e.code);
    s.entries += 1;
    if (e.verified_date > s.lastVerified) s.lastVerified = e.verified_date;
    byUrl.set(e.source_url, s);
  }
  for (const set of sets) {
    for (const item of [...set.eligibility, ...set.documents, ...set.process_steps]) {
      const s = byUrl.get(item.source_url) ?? {
        url: item.source_url, title: item.source_title, visas: new Set<string>(), entries: 0, lastVerified: item.verified_date,
      };
      s.visas.add(set.visa_type);
      s.entries += 1;
      if (item.verified_date > s.lastVerified) s.lastVerified = item.verified_date;
      byUrl.set(item.source_url, s);
    }
  }
  return Array.from(byUrl.values()).sort((a, b) => b.entries - a.entries);
}

export default function AboutPage() {
  const [sources, setSources] = useState<Source[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      getRequirements("F-1"),
      getRequirements("H-1B"),
      getCatalog().catch(() => null), // the checklist sources still show if the catalog fails
    ])
      .then(([f1, h1b, catalog]) =>
        setSources(collectSources([f1, h1b], catalog ? catalog.categories.flatMap((g) => g.entries) : [])),
      )
      .catch((err) => setError(err instanceof RequirementsError ? err.message : "Could not load the source list."));
  }, []);

  return (
    <div className="max-w-3xl mx-auto px-4 py-10 space-y-10">
      <header>
        <h1 className="text-3xl font-bold text-slate-900 mb-3">About VisaPath</h1>
        <p className="text-slate-600">
          VisaPath helps people work out which U.S. visa fits their plans and what it takes to get it. It has a full,
          step-by-step checklist for the <strong>F-1 student visa</strong> and the <strong>H-1B specialty occupation
          work visa</strong>, and an overview of <Link href="/visas" className="text-brand-600 hover:text-brand-700">every
          common U.S. visa</Link> (work, study, exchange, visit, family and green cards). Everything it tells you comes
          from official U.S. government pages, and every item links to the page it came from.
        </p>
      </header>

      <section>
        <h2 className="text-xl font-semibold text-slate-900 mb-3">How it works</h2>
        <ol className="list-decimal pl-5 space-y-2 text-slate-700">
          <li>You describe your situation in the <Link href="/chat" className="text-brand-600 hover:text-brand-700">assistant</Link> or answer the <Link href="/intake" className="text-brand-600 hover:text-brand-700">short form</Link>.</li>
          <li>Written rules match you to F-1 or H-1B. If something is missing, you get asked for it instead of a guess. If neither fits (for example, your employer can&apos;t sponsor an H-1B), you get other visas to look into, each with the condition it depends on.</li>
          <li>Your checklist shows each eligibility rule, document and step with its source and the date it was last checked.</li>
          <li>
            When you ask a question, the assistant finds the relevant official passages and writes an answer from
            those passages only. A separate fact-check compares the answer with the sources. If it finds a claim the
            sources don&apos;t support, the answer is rewritten once; if it still can&apos;t be verified, you get the
            official links instead of an answer.
          </li>
        </ol>
      </section>

      <section>
        <h2 className="text-xl font-semibold text-slate-900 mb-3">Sources</h2>
        {error ? (
          <div role="alert" className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            <AlertTriangle className="w-4 h-4 flex-none mt-0.5" /> {error}
          </div>
        ) : !sources ? (
          <div role="status" className="flex items-center gap-2 text-sm text-slate-500">
            <Loader2 className="w-4 h-4 animate-spin" /> Loading sources…
          </div>
        ) : (
          <ul className="space-y-2" data-testid="sources">
            {sources.map((s) => (
              <li key={s.url} className="rounded-xl border border-slate-200 bg-white p-4">
                <a href={s.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-start gap-1.5 font-medium text-brand-600 hover:text-brand-700 break-words">
                  <ExternalLink className="w-4 h-4 flex-none mt-0.5" /> {s.title}
                </a>
                <p className="mt-1 text-xs text-slate-500">
                  {Array.from(s.visas).join(", ")} · used for {s.entries} {s.entries === 1 ? "entry" : "entries"} · last verified {formatDate(s.lastVerified)}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section>
        <h2 className="text-xl font-semibold text-slate-900 mb-3">Limits</h2>
        <ul className="list-disc pl-5 space-y-2 text-slate-700">
          <li>Only the F-1 and H-1B have full checklists. Other visas have a short overview (who it&apos;s for, key requirements, the official page); the official page has the full rules. Visas outside the catalog and citizenship questions are declined rather than guessed.</li>
          <li>Matching uses a few simple rules (study with a school and program → F-1; work with a job offer from an employer that will sponsor → H-1B). Other visas are only suggested, never matched. It doesn&apos;t assess whether you personally qualify, and it can&apos;t predict whether you&apos;ll be approved.</li>
          <li>The information is checked by hand against the official pages on the date shown. Rules and fees change; always confirm on the linked page before acting.</li>
          <li>Answers can only be as complete as the sources we hold. If something isn&apos;t covered, the assistant says so.</li>
          <li>The AI assistant can be wrong despite the fact-check. Treat it as a guide to the official pages, not a replacement for them.</li>
        </ul>
      </section>

      <section>
        <h2 className="text-xl font-semibold text-slate-900 mb-3">Your data</h2>
        <p className="text-slate-700">
          Your answers and chat messages are stored so we can show your results and continue your conversation. Our
          debugging logs don&apos;t keep what you wrote: they keep message lengths, the visa we matched, and the answers
          we generated, with names of schools, jobs, e-mail addresses and phone numbers removed. Logs are deleted after
          30 days.
        </p>
      </section>

      <Disclaimer />
    </div>
  );
}
