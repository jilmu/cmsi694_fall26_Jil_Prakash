"use client";

import { Suspense } from "react";
import IntakeScreen, { Spinner } from "@/components/intake/IntakeScreen";

// useSearchParams (in IntakeScreen) needs a Suspense boundary for static rendering.
export default function IntakePage() {
  return (
    <Suspense fallback={<Spinner />}>
      <IntakeScreen />
    </Suspense>
  );
}
