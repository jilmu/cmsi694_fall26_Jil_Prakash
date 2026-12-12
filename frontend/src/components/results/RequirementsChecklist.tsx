"use client";

import { useEffect, useState } from "react";
import { Check, CheckCircle2, ExternalLink, FileText, ListOrdered, Printer } from "lucide-react";
import {
  formatDate,
  hasCitation,
  type RequirementItem,
  type VisaRequirements,
} from "@/lib/requirements";

const storageKey = (visa: string) => `visapath-checklist-${visa}`;

/** Ticked document and step slugs for one visa, kept in this browser only (no account). */
function useProgress(visa: string) {
  const [done, setDone] = useState<Set<string>>(new Set());
  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(storageKey(visa));
      setDone(new Set(saved ? (JSON.parse(saved) as string[]) : []));
    } catch {
      setDone(new Set());
    }
  }, [visa]);
  function toggle(slug: string) {
    setDone((prev) => {
      const next = new Set(prev);
      if (next.has(slug)) next.delete(slug);
      else next.add(slug);
      try {
        window.localStorage.setItem(storageKey(visa), JSON.stringify(Array.from(next)));
      } catch {
        // storage full or blocked: progress just isn't kept
      }
      return next;
    });
  }
  return { done, toggle };
}

/** Eligibility, documents and steps for one visa, grouped by category. Uncited items never render.
 *  Documents and steps can be ticked off; progress is saved in the browser. */
export default function RequirementsChecklist({ data }: { data: VisaRequirements }) {
  const eligibility = data.eligibility.filter(hasCitation);
  const documents = data.documents.filter(hasCitation);
  const steps = data.process_steps.filter(hasCitation);
  const { done, toggle } = useProgress(data.visa_type);
  const trackable = [...documents, ...steps];
  const completed = trackable.filter((i) => done.has(i.slug)).length;
  const pct = trackable.length ? Math.round((completed / trackable.length) * 100) : 0;

  return (
    <div data-testid="requirements-checklist">
      {trackable.length > 0 && (
        <div className="mb-8 rounded-xl border border-slate-200 bg-white p-4 shadow-sm print:hidden">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-sm font-semibold text-slate-900" data-testid="progress">
                {completed} of {trackable.length} documents and steps done
              </p>
              <p className="text-xs text-slate-500">Tick items off as you go. Saved in this browser only.</p>
            </div>
            <button
              type="button"
              onClick={() => window.print()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <Printer className="w-4 h-4" /> Print checklist
            </button>
          </div>
          <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-100" aria-hidden>
            <div className="h-full rounded-full bg-green-500 transition-all" style={{ width: `${pct}%` }} />
          </div>
        </div>
      )}
      <Section icon={CheckCircle2} title="Eligibility" count={eligibility.length}>
        <ul className="space-y-3">
          {eligibility.map((item) => (
            <Card key={item.id} item={item} />
          ))}
        </ul>
      </Section>

      <Section icon={FileText} title="Documents" count={documents.length}>
        <ul className="space-y-3">
          {documents.map((item) => (
            <Card key={item.id} item={item} checked={done.has(item.slug)} onToggle={() => toggle(item.slug)}>
              {item.purpose && (
                <p className="mt-2 text-sm text-slate-700">
                  <span className="font-medium">Why: </span>
                  {item.purpose}
                </p>
              )}
            </Card>
          ))}
        </ul>
      </Section>

      <Section icon={ListOrdered} title="Steps" count={steps.length}>
        <ol className="space-y-3">
          {steps.map((item) => (
            <Card
              key={item.id}
              item={item}
              step={item.step_order ?? undefined}
              checked={done.has(item.slug)}
              onToggle={() => toggle(item.slug)}
            />
          ))}
        </ol>
      </Section>
    </div>
  );
}

function Section({
  icon: Icon,
  title,
  count,
  children,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  count: number;
  children: React.ReactNode;
}) {
  if (count === 0) return null;
  return (
    <section className="mb-10" aria-label={title}>
      <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900 mb-4">
        <Icon className="w-5 h-5 text-brand-600" />
        {title}
        <span className="text-sm font-normal text-slate-500">({count})</span>
      </h2>
      {children}
    </section>
  );
}

function Card({
  item,
  step,
  checked,
  onToggle,
  children,
}: {
  item: RequirementItem;
  step?: number;
  checked?: boolean;
  onToggle?: () => void;
  children?: React.ReactNode;
}) {
  return (
    <li
      className={`flex gap-3 sm:gap-4 rounded-xl border p-4 sm:p-5 break-inside-avoid transition-colors ${
        checked ? "border-green-200 bg-green-50/60" : "border-slate-200 bg-white"
      }`}
      data-testid="requirement-item"
    >
      {onToggle && (
        <button
          type="button"
          role="checkbox"
          aria-checked={!!checked}
          aria-label={`Mark "${item.title}" as done`}
          onClick={onToggle}
          className={`mt-0.5 flex h-6 w-6 flex-none items-center justify-center rounded-md border-2 transition-colors ${
            checked ? "border-green-600 bg-green-600 text-white" : "border-slate-300 bg-white hover:border-brand-400"
          }`}
        >
          {checked && <Check className="w-4 h-4" strokeWidth={3} />}
        </button>
      )}
      {step !== undefined && (
        <span className="flex-none w-7 h-7 rounded-full bg-brand-50 text-brand-700 text-sm font-semibold flex items-center justify-center">
          {step}
        </span>
      )}
      <div className="min-w-0">
        <h3 className={`font-medium ${checked ? "text-slate-500 line-through decoration-slate-400" : "text-slate-900"}`}>{item.title}</h3>
        <p className="mt-1 text-sm text-slate-600">{item.text}</p>
        {children}
        <p className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
          <a
            href={item.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-brand-600 hover:text-brand-700 break-words"
          >
            <ExternalLink className="w-3.5 h-3.5 flex-none" />
            {item.source_title}
          </a>
          <span>Last verified {formatDate(item.verified_date)}</span>
        </p>
      </div>
    </li>
  );
}
