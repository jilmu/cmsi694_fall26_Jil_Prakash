"use client";

import { ExternalLink, Clock, ArrowRight } from "lucide-react";
import type { VisaResult } from "@/lib/types";
import { SUBCATEGORY_COLORS, SUBCATEGORY_LABELS } from "@/lib/types";
import Link from "next/link";

const COUNTRY_FLAGS: Record<string, string> = {
  USA: "🇺🇸",
  CAN: "🇨🇦",
  GBR: "🇬🇧",
  AUS: "🇦🇺",
  DEU: "🇩🇪",
};

interface VisaCardProps {
  visa: VisaResult;
}

export default function VisaCard({ visa }: VisaCardProps) {
  const flag = COUNTRY_FLAGS[visa.country] || "🌐";
  const processingText =
    visa.processing_days_min && visa.processing_days_max
      ? `${visa.processing_days_min}–${visa.processing_days_max} days`
      : "Varies";

  const isStale = visa.last_scraped
    ? (Date.now() - new Date(visa.last_scraped).getTime()) > 30 * 24 * 60 * 60 * 1000
    : false;

  return (
    <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm hover:shadow-md transition-shadow">
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-1.5">
            <span className="text-lg">{flag}</span>
            <span className={`badge ${SUBCATEGORY_COLORS[visa.subcategory]}`}>
              {SUBCATEGORY_LABELS[visa.subcategory]}
            </span>
            {isStale && (
              <span className="badge bg-orange-100 text-orange-700 text-xs">
                ⚠️ May be outdated
              </span>
            )}
          </div>

          <h4 className="font-semibold text-slate-900 text-sm">
            {visa.visa_code} — {visa.visa_name}
          </h4>

          <div className="flex items-center gap-3 mt-2 text-xs text-slate-500">
            <span className="flex items-center gap-1">
              <Clock className="w-3 h-3" />
              {processingText}
            </span>
            {visa.last_scraped && (
              <span>
                Updated {new Date(visa.last_scraped).toLocaleDateString()}
              </span>
            )}
          </div>
        </div>

        <div className="flex flex-col items-end gap-2 flex-shrink-0">
          {visa.source_url && (
            <a
              href={visa.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-brand-600 hover:text-brand-700"
              title="View official source"
            >
              <ExternalLink className="w-4 h-4" />
            </a>
          )}
          <Link
            href={`/explore`}
            className="text-xs text-brand-600 hover:text-brand-700 flex items-center gap-1"
          >
            Details <ArrowRight className="w-3 h-3" />
          </Link>
        </div>
      </div>
    </div>
  );
}
