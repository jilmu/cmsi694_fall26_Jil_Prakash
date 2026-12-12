"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { AlertTriangle, BadgeCheck, ExternalLink, Loader2, Search } from "lucide-react";
import Disclaimer from "@/components/results/Disclaimer";
import { formatDate } from "@/lib/requirements";
import { CatalogError, getCatalog, matchesQuery, type Catalog, type CatalogCategory, type CatalogEntry } from "@/lib/catalog";

type Filter = CatalogCategory | "all";

export default function VisaCatalog() {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("all");

  useEffect(() => {
    getCatalog()
      .then(setCatalog)
      .catch((err) => setError(err instanceof CatalogError ? err.message : "Could not load the visa list."));
  }, []);

  const groups = useMemo(() => {
    if (!catalog) return [];
    return catalog.categories
      .filter((g) => filter === "all" || g.key === filter)
      .map((g) => ({ ...g, entries: g.entries.filter((e) => matchesQuery(e, query)) }))
      .filter((g) => g.entries.length > 0);
  }, [catalog, filter, query]);

  return (
    <div className="max-w-5xl mx-auto px-4 py-8 sm:py-10">
      <h1 className="text-3xl font-bold text-slate-900">All U.S. visas</h1>
      <p className="mt-2 max-w-3xl text-slate-600">
        Every common U.S. visa and green card category: who it&apos;s for, the key requirements and its official page.
        The F-1 and H-1B also have a full, step-by-step checklist. For anything else, the official page has the details.
      </p>

      {error ? (
        <div role="alert" className="mt-8 flex items-start gap-3 rounded-2xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">
          <AlertTriangle className="w-5 h-5 flex-none" /> {error}
        </div>
      ) : !catalog ? (
        <div role="status" className="flex flex-col items-center gap-3 py-20 text-slate-500">
          <Loader2 className="w-7 h-7 animate-spin" />
          <p className="text-sm">Loading visas…</p>
        </div>
      ) : (
        <>
          <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:items-center">
            <label className="relative flex-1">
              <span className="sr-only">Search visas</span>
              <Search className="pointer-events-none absolute left-3 top-1/2 w-4 h-4 -translate-y-1/2 text-slate-400" />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search, e.g. TN, nurse, investor, Canada"
                className="w-full rounded-xl border border-slate-300 py-2.5 pl-9 pr-3 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100"
              />
            </label>
          </div>
          <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Filter by category">
            {[{ key: "all" as Filter, label: `All (${catalog.count})` }, ...catalog.categories.map((g) => ({ key: g.key as Filter, label: g.label }))].map((f) => (
              <button
                key={f.key}
                onClick={() => setFilter(f.key)}
                aria-pressed={filter === f.key}
                className={`rounded-full px-3 py-1.5 text-xs font-medium ${
                  filter === f.key ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>

          {groups.length === 0 ? (
            <p className="mt-10 text-center text-sm text-slate-500">
              No visa matches &quot;{query}&quot;. VisaPath may not cover it yet; check uscis.gov and travel.state.gov.
            </p>
          ) : (
            groups.map((g) => (
              <section key={g.key} className="mt-8">
                <h2 className="text-lg font-semibold text-slate-900">{g.label}</h2>
                <ul className="mt-3 grid gap-3 md:grid-cols-2">
                  {g.entries.map((e) => (
                    <VisaCard key={e.code} entry={e} />
                  ))}
                </ul>
              </section>
            ))
          )}
        </>
      )}

      <Disclaimer />
    </div>
  );
}

function VisaCard({ entry: e }: { entry: CatalogEntry }) {
  return (
    <li className="rounded-2xl border border-slate-200 bg-white p-5" data-testid="visa-card" id={e.code}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xl font-bold text-slate-900">{e.code}</p>
          <p className="text-sm text-slate-700">{e.name}</p>
        </div>
        {e.full_checklist && (
          <span className="inline-flex flex-none items-center gap-1 rounded-full bg-green-50 px-2.5 py-1 text-xs font-medium text-green-800">
            <BadgeCheck className="w-3.5 h-3.5" /> Full checklist
          </span>
        )}
      </div>
      <p className="mt-2 text-sm text-slate-600">{e.summary}</p>
      {e.nationality_note && <p className="mt-1 text-xs font-medium text-amber-700">{e.nationality_note}</p>}

      <details className="mt-3 text-sm">
        <summary className="cursor-pointer font-medium text-brand-600 hover:text-brand-700">Key requirements and details</summary>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-slate-700">
          {e.requirements.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
        <dl className="mt-3 space-y-2 text-slate-700">
          {e.who_applies && <Detail label="Who applies">{e.who_applies}</Detail>}
          {e.stay && <Detail label="How long">{e.stay}</Detail>}
          {e.dependents && <Detail label="Family">{e.dependents}</Detail>}
        </dl>
      </details>

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
        <a href={e.source_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-medium text-brand-600 hover:text-brand-700">
          <ExternalLink className="w-3.5 h-3.5" /> {e.source_title}
        </a>
        <span>Last verified {formatDate(e.verified_date)}</span>
        {e.full_checklist && (
          <Link href={`/requirements/${encodeURIComponent(e.code)}`} className="font-medium text-green-700 hover:text-green-800">
            Open the full checklist →
          </Link>
        )}
      </div>
    </li>
  );
}

function Detail({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}
