"use client";

// Direct view of one visa's requirements, e.g. /requirements/H-1B. Users normally arrive at
// /results/{profileId} from the intake form; this page reuses the same checklist.

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Loader2 } from "lucide-react";
import Disclaimer from "@/components/results/Disclaimer";
import RequirementsChecklist from "@/components/results/RequirementsChecklist";
import {
  RequirementsError,
  VISA_NAMES,
  formatDate,
  getRequirements,
  type VisaRequirements,
} from "@/lib/requirements";

export default function RequirementsPage() {
  const params = useParams<{ visaType: string }>();
  const visaType = decodeURIComponent(params.visaType);
  const [data, setData] = useState<VisaRequirements | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setData(null);
    setError(null);
    getRequirements(visaType)
      .then(setData)
      .catch((err) =>
        setError(err instanceof RequirementsError ? err.message : "Could not load requirements.")
      );
  }, [visaType]);

  return (
    <div className="max-w-3xl mx-auto px-4 py-10">
      {error ? (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      ) : !data ? (
        <div role="status" className="flex justify-center py-16 text-slate-400">
          <Loader2 className="w-6 h-6 animate-spin" />
        </div>
      ) : (
        <>
          <div className="mb-8">
            <h1 className="text-3xl font-bold text-slate-900 mb-2">
              {VISA_NAMES[data.visa_type] ?? data.visa_type} requirements
            </h1>
            <p className="text-slate-600">
              Every item links to the official government page it comes from. Last verified{" "}
              {formatDate(data.last_verified)}.
            </p>
          </div>
          <RequirementsChecklist data={data} />
        </>
      )}
      <Disclaimer />
    </div>
  );
}
