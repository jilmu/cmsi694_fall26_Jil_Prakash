"use client";

import { useParams } from "next/navigation";
import ResultsView from "@/components/results/ResultsView";

// Intake submission redirects here: matched visa + cited requirements checklist, or what's missing.
export default function ResultsPage() {
  const params = useParams<{ profileId: string }>();
  return <ResultsView profileId={decodeURIComponent(params.profileId)} />;
}
