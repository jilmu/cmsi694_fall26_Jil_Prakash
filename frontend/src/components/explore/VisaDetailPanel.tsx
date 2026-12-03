"use client";

import { useEffect, useState } from "react";
import { ExternalLink, Clock, DollarSign, FileText, CheckCircle, XCircle } from "lucide-react";
import { getVisa } from "@/lib/api";
import type { Visa, VisaWithDetails } from "@/lib/types";
import { SUBCATEGORY_COLORS, SUBCATEGORY_LABELS } from "@/lib/types";
import Link from "next/link";

interface VisaDetailPanelProps {
  visa: Visa;
}

const COUNTRY_FLAGS: Record<string, string> = {
  USA: "🇺🇸",
  CAN: "🇨🇦",
  GBR: "🇬🇧",
  AUS: "🇦🇺",
  DEU: "🇩🇪",
};

export default function VisaDetailPanel({ visa }: VisaDetailPanelProps) {
  const [details, setDetails] = useState<VisaWithDetails | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    loadDetails(visa.id);
  }, [visa.id]);

  async function loadDetails(visaId: string) {
    setLoading(true);
    try {
      const data = await getVisa(visaId);
      setDetails(data);
    } catch (err) {
      console.error("Failed to load visa details:", err);
    } finally {
      setLoading(false);
    }
  }

  if (loading) {
    return (
      <div className="card p-8 flex items-center justify-center">
        <div className="w-8 h-8 border-2 border-brand-600 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  const displayVisa = details || visa;
  const flag = COUNTRY_FLAGS[visa.country] || "🌐";
  const fees = details?.fees || [];
  const requirements = details?.requirements?.[0];

  const totalApplicantCost = fees
    .filter((f) => f.who_pays !== "employer")
    .reduce((sum, f) => sum + (f.amount_usd || f.amount), 0);

  const isStale = visa.last_scraped
    ? (Date.now() - new Date(visa.last_scraped).getTime()) > 30 * 24 * 60 * 60 * 1000
    : false;

  return (
    <div className="card overflow-hidden">
      {/* Header */}
      <div className="bg-gradient-to-br from-brand-600 to-brand-800 text-white p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="text-3xl">{flag}</span>
              <span className={`badge bg-white/20 text-white border-0`}>
                {SUBCATEGORY_LABELS[visa.subcategory]}
              </span>
              {visa.leads_to_pr && (
                <span className="badge bg-accent-500/20 text-accent-200 border-0">→ PR</span>
              )}
            </div>
            <h2 className="text-xl font-bold">{visa.visa_code}</h2>
            <p className="text-brand-200 text-sm mt-0.5">{visa.visa_name}</p>
          </div>
          {visa.source_url && (
            <a
              href={visa.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-1.5 text-sm bg-white/10 hover:bg-white/20 px-3 py-1.5 rounded-lg transition-colors flex-shrink-0"
            >
              <ExternalLink className="w-4 h-4" />
              Official Source
            </a>
          )}
        </div>

        {isStale && (
          <div className="mt-3 bg-orange-500/20 border border-orange-400/30 rounded-lg px-3 py-2 text-sm text-orange-200">
            ⚠️ Data may be outdated (last scraped {visa.last_scraped ? new Date(visa.last_scraped).toLocaleDateString() : "unknown"})
          </div>
        )}
      </div>

      <div className="p-6 space-y-6">
        {/* Key stats */}
        <div className="grid grid-cols-3 gap-4">
          <div className="text-center p-3 bg-slate-50 rounded-lg">
            <Clock className="w-5 h-5 text-brand-600 mx-auto mb-1" />
            <div className="text-sm font-semibold text-slate-900">
              {visa.processing_days_min && visa.processing_days_max
                ? `${visa.processing_days_min}–${visa.processing_days_max}`
                : "Varies"}
            </div>
            <div className="text-xs text-slate-500">Days Processing</div>
          </div>
          <div className="text-center p-3 bg-slate-50 rounded-lg">
            <DollarSign className="w-5 h-5 text-brand-600 mx-auto mb-1" />
            <div className="text-sm font-semibold text-slate-900">
              {totalApplicantCost > 0
                ? `~$${Math.round(totalApplicantCost).toLocaleString()}`
                : "Varies"}
            </div>
            <div className="text-xs text-slate-500">Approx. Cost USD</div>
          </div>
          <div className="text-center p-3 bg-slate-50 rounded-lg">
            <FileText className="w-5 h-5 text-brand-600 mx-auto mb-1" />
            <div className="text-sm font-semibold text-slate-900">
              {visa.duration_months ? `${visa.duration_months}mo` : "Permanent"}
            </div>
            <div className="text-xs text-slate-500">Duration</div>
          </div>
        </div>

        {/* Description */}
        {visa.description && (
          <div>
            <h3 className="font-semibold text-slate-900 mb-2">Overview</h3>
            <p className="text-sm text-slate-600 leading-relaxed">{visa.description}</p>
          </div>
        )}

        {/* Requirements */}
        {requirements && (
          <div>
            <h3 className="font-semibold text-slate-900 mb-3">Key Requirements</h3>
            <div className="space-y-2">
              {requirements.min_education && (
                <div className="flex items-center justify-between text-sm">
                  <span className="text-slate-600">Minimum Education</span>
                  <span className="font-medium capitalize">{requirements.min_education.replace("_", " ")}</span>
                </div>
              )}
              {requirements.min_experience_yrs != null && (
                <div className="flex items-center justify-between text-sm">
                  <span className="text-slate-600">Min. Experience</span>
                  <span className="font-medium">{requirements.min_experience_yrs} years</span>
                </div>
              )}
              {requirements.min_funds_usd != null && (
                <div className="flex items-center justify-between text-sm">
                  <span className="text-slate-600">Min. Funds</span>
                  <span className="font-medium">${requirements.min_funds_usd.toLocaleString()} USD</span>
                </div>
              )}
              {requirements.points_minimum != null && (
                <div className="flex items-center justify-between text-sm">
                  <span className="text-slate-600">Min. Points</span>
                  <span className="font-medium">{requirements.points_minimum}</span>
                </div>
              )}
              {requirements.language_min_score && (
                <div className="flex items-center justify-between text-sm">
                  <span className="text-slate-600">Language</span>
                  <span className="font-medium">
                    {Object.entries(requirements.language_min_score)
                      .map(([k, v]) => `${k} ${v}`)
                      .join(", ")}
                  </span>
                </div>
              )}

              <div className="flex items-center gap-4 pt-1">
                <span className={`flex items-center gap-1.5 text-xs ${requirements.sponsor_required ? "text-orange-600" : "text-green-600"}`}>
                  {requirements.sponsor_required ? <XCircle className="w-3.5 h-3.5" /> : <CheckCircle className="w-3.5 h-3.5" />}
                  {requirements.sponsor_required ? "Sponsor required" : "No sponsor needed"}
                </span>
                <span className={`flex items-center gap-1.5 text-xs ${requirements.job_offer_required ? "text-orange-600" : "text-green-600"}`}>
                  {requirements.job_offer_required ? <XCircle className="w-3.5 h-3.5" /> : <CheckCircle className="w-3.5 h-3.5" />}
                  {requirements.job_offer_required ? "Job offer required" : "No job offer needed"}
                </span>
              </div>
            </div>
          </div>
        )}

        {/* Fees */}
        {fees.length > 0 && (
          <div>
            <h3 className="font-semibold text-slate-900 mb-3">Fee Schedule</h3>
            <div className="space-y-1">
              {fees.slice(0, 5).map((fee) => (
                <div key={fee.id} className="flex items-center justify-between text-sm py-1 border-b border-slate-100 last:border-0">
                  <span className="text-slate-600">{fee.fee_type}</span>
                  <div className="text-right">
                    <span className="font-medium">
                      {fee.amount.toLocaleString()} {fee.currency}
                    </span>
                    {fee.who_pays === "employer" && (
                      <span className="text-xs text-slate-400 ml-1">(employer)</span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Ask AI button */}
        <Link
          href={`/chat?q=Tell me about the ${visa.visa_code} ${visa.visa_name} in ${visa.country}`}
          className="btn-primary w-full justify-center"
        >
          Ask AI about this visa
        </Link>
      </div>
    </div>
  );
}
