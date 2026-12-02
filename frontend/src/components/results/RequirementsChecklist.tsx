import { CheckCircle2, ExternalLink, FileText, ListOrdered } from "lucide-react";
import {
  formatDate,
  hasCitation,
  type RequirementItem,
  type VisaRequirements,
} from "@/lib/requirements";

/** Eligibility, documents and steps for one visa, grouped by category. Uncited items never render. */
export default function RequirementsChecklist({ data }: { data: VisaRequirements }) {
  const eligibility = data.eligibility.filter(hasCitation);
  const documents = data.documents.filter(hasCitation);
  const steps = data.process_steps.filter(hasCitation);

  return (
    <div data-testid="requirements-checklist">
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
            <Card key={item.id} item={item}>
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
            <Card key={item.id} item={item} step={item.step_order ?? undefined} />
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
  children,
}: {
  item: RequirementItem;
  step?: number;
  children?: React.ReactNode;
}) {
  return (
    <li className="flex gap-3 sm:gap-4 bg-white rounded-xl border border-slate-200 p-4 sm:p-5" data-testid="requirement-item">
      {step !== undefined && (
        <span className="flex-none w-7 h-7 rounded-full bg-brand-50 text-brand-700 text-sm font-semibold flex items-center justify-center">
          {step}
        </span>
      )}
      <div className="min-w-0">
        <h3 className="font-medium text-slate-900">{item.title}</h3>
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
