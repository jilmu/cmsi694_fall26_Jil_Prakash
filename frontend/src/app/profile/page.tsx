"use client";

import { useState } from "react";
import ProfileForm from "@/components/profile/ProfileForm";
import type { UserProfile } from "@/lib/types";
import { createProfile } from "@/lib/api";
import { CheckCircle } from "lucide-react";

export default function ProfilePage() {
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSave(profile: UserProfile) {
    setSaving(true);
    setError(null);
    try {
      await createProfile(profile);
      setSaved(true);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to save profile. Please try again."
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="max-w-2xl mx-auto px-4 py-10">
      <div className="mb-8">
        <h1 className="text-3xl font-bold text-slate-900 mb-2">Your Profile</h1>
        <p className="text-slate-600">
          Complete your profile to receive personalised eligibility scores and visa recommendations.
        </p>
      </div>

      {saved ? (
        <div className="card p-8 text-center">
          <CheckCircle className="w-16 h-16 text-accent-500 mx-auto mb-4" />
          <h2 className="text-xl font-semibold text-slate-900 mb-2">Profile Saved!</h2>
          <p className="text-slate-600 mb-6">
            Your profile has been saved. Head to the AI chat to get personalised visa recommendations.
          </p>
          <a href="/chat" className="btn-primary">
            Chat with AI Advisor
          </a>
        </div>
      ) : (
        <>
          {error && (
            <div className="mb-4 p-4 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">
              {error}
            </div>
          )}
          <ProfileForm onSave={handleSave} saving={saving} />
        </>
      )}
    </div>
  );
}
