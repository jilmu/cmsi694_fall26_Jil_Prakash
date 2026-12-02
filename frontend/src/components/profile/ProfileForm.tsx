"use client";

import { useState } from "react";
import type { EducationLevel, UserProfile } from "@/lib/types";
import { ChevronRight, ChevronLeft, Save } from "lucide-react";

interface ProfileFormProps {
  onSave: (profile: UserProfile) => void;
  saving: boolean;
  initialProfile?: Partial<UserProfile>;
}

const EDUCATION_OPTIONS: Array<{ value: EducationLevel; label: string }> = [
  { value: "none", label: "No formal education" },
  { value: "high_school", label: "High school / Secondary" },
  { value: "diploma", label: "Diploma / Certificate" },
  { value: "bachelor", label: "Bachelor's degree" },
  { value: "master", label: "Master's degree" },
  { value: "phd", label: "PhD / Doctorate" },
];

const NATIONALITIES = [
  { code: "IN", label: "Indian" },
  { code: "CN", label: "Chinese" },
  { code: "PH", label: "Filipino" },
  { code: "NG", label: "Nigerian" },
  { code: "GB", label: "British" },
  { code: "US", label: "American" },
  { code: "CA", label: "Canadian" },
  { code: "AU", label: "Australian" },
  { code: "PK", label: "Pakistani" },
  { code: "BD", label: "Bangladeshi" },
  { code: "BR", label: "Brazilian" },
  { code: "MX", label: "Mexican" },
  { code: "TR", label: "Turkish" },
  { code: "EG", label: "Egyptian" },
  { code: "ZA", label: "South African" },
  { code: "GH", label: "Ghanaian" },
  { code: "KE", label: "Kenyan" },
  { code: "DE", label: "German" },
  { code: "FR", label: "French" },
  { code: "IT", label: "Italian" },
];

const DESTINATIONS = [
  { code: "USA", label: "United States" },
  { code: "CAN", label: "Canada" },
  { code: "GBR", label: "United Kingdom" },
  { code: "AUS", label: "Australia" },
  { code: "DEU", label: "Germany" },
  { code: "NZL", label: "New Zealand" },
  { code: "SGP", label: "Singapore" },
  { code: "ARE", label: "UAE / Dubai" },
  { code: "NLD", label: "Netherlands" },
  { code: "IRL", label: "Ireland" },
];

const PURPOSES = [
  { value: "work", label: "Work" },
  { value: "study", label: "Study" },
  { value: "pr", label: "Permanent Residence" },
  { value: "nomad", label: "Digital Nomad" },
  { value: "family", label: "Join Family" },
  { value: "tourist", label: "Tourism / Visit" },
];

const STEPS = [
  { id: 1, label: "Personal" },
  { id: 2, label: "Experience" },
  { id: 3, label: "Language" },
  { id: 4, label: "Goals" },
];

export default function ProfileForm({ onSave, saving, initialProfile }: ProfileFormProps) {
  const [step, setStep] = useState(1);
  const [profile, setProfile] = useState<UserProfile>({
    email: initialProfile?.email || "",
    nationality: initialProfile?.nationality || "",
    age: initialProfile?.age,
    education: initialProfile?.education,
    experience_yrs: initialProfile?.experience_yrs,
    language_scores: initialProfile?.language_scores || {},
    funds_usd: initialProfile?.funds_usd,
    occupation: initialProfile?.occupation || "",
    destination_countries: initialProfile?.destination_countries || [],
    visa_purpose: initialProfile?.visa_purpose || "",
  });

  function update(field: keyof UserProfile, value: unknown) {
    setProfile((prev) => ({ ...prev, [field]: value }));
  }

  function completeness(): number {
    const fields = [
      profile.email,
      profile.nationality,
      profile.age,
      profile.education,
      profile.experience_yrs,
      profile.occupation,
      profile.destination_countries?.length,
      profile.visa_purpose,
    ];
    const filled = fields.filter(Boolean).length;
    return Math.round((filled / fields.length) * 100);
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    onSave(profile);
  }

  const pct = completeness();

  return (
    <form onSubmit={handleSubmit} className="space-y-6">
      {/* Progress */}
      <div className="card p-4">
        <div className="flex items-center justify-between mb-2">
          <span className="text-sm font-medium text-slate-700">Profile completeness</span>
          <span className="text-sm font-bold text-brand-600">{pct}%</span>
        </div>
        <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
          <div
            className="h-full bg-brand-600 rounded-full transition-all duration-500"
            style={{ width: `${pct}%` }}
          />
        </div>
      </div>

      {/* Step indicators */}
      <div className="flex items-center justify-between">
        {STEPS.map((s, i) => (
          <div key={s.id} className="flex items-center">
            <button
              type="button"
              onClick={() => setStep(s.id)}
              className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium transition-colors ${
                step === s.id
                  ? "bg-brand-600 text-white"
                  : step > s.id
                  ? "bg-accent-500 text-white"
                  : "bg-slate-100 text-slate-500"
              }`}
            >
              {step > s.id ? "✓" : s.id}
            </button>
            <span
              className={`ml-2 text-sm hidden sm:block ${
                step === s.id ? "text-brand-700 font-medium" : "text-slate-500"
              }`}
            >
              {s.label}
            </span>
            {i < STEPS.length - 1 && (
              <div className="mx-3 h-px flex-1 bg-slate-200 min-w-[20px]" />
            )}
          </div>
        ))}
      </div>

      {/* Step 1: Personal */}
      {step === 1 && (
        <div className="card p-6 space-y-5">
          <h2 className="text-lg font-semibold text-slate-900">Personal Information</h2>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">
              Email Address
            </label>
            <input
              type="email"
              value={profile.email || ""}
              onChange={(e) => update("email", e.target.value)}
              className="input"
              placeholder="you@example.com"
              required
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">
              Nationality
            </label>
            <select
              value={profile.nationality || ""}
              onChange={(e) => update("nationality", e.target.value)}
              className="input"
            >
              <option value="">Select nationality</option>
              {NATIONALITIES.map((n) => (
                <option key={n.code} value={n.code}>{n.label}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">Age</label>
            <input
              type="number"
              value={profile.age || ""}
              onChange={(e) => update("age", e.target.value ? parseInt(e.target.value) : undefined)}
              className="input"
              placeholder="e.g. 28"
              min={16}
              max={80}
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">
              Highest Education Level
            </label>
            <select
              value={profile.education || ""}
              onChange={(e) => update("education", e.target.value as EducationLevel)}
              className="input"
            >
              <option value="">Select education level</option>
              {EDUCATION_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>{opt.label}</option>
              ))}
            </select>
          </div>
        </div>
      )}

      {/* Step 2: Experience */}
      {step === 2 && (
        <div className="card p-6 space-y-5">
          <h2 className="text-lg font-semibold text-slate-900">Work Experience</h2>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">
              Years of Work Experience
            </label>
            <input
              type="number"
              value={profile.experience_yrs || ""}
              onChange={(e) => update("experience_yrs", e.target.value ? parseInt(e.target.value) : undefined)}
              className="input"
              placeholder="e.g. 5"
              min={0}
              max={50}
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">
              Occupation / Job Title
            </label>
            <input
              type="text"
              value={profile.occupation || ""}
              onChange={(e) => update("occupation", e.target.value)}
              className="input"
              placeholder="e.g. Software Engineer, Nurse, Accountant"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1.5">
              Available Funds (USD)
            </label>
            <input
              type="number"
              value={profile.funds_usd || ""}
              onChange={(e) => update("funds_usd", e.target.value ? parseFloat(e.target.value) : undefined)}
              className="input"
              placeholder="e.g. 15000"
              min={0}
            />
            <p className="text-xs text-slate-500 mt-1">
              Accessible savings for settlement / proof of funds requirements
            </p>
          </div>
        </div>
      )}

      {/* Step 3: Language */}
      {step === 3 && (
        <div className="card p-6 space-y-5">
          <h2 className="text-lg font-semibold text-slate-900">Language Scores</h2>
          <p className="text-sm text-slate-600">
            Enter your test scores if you have them. Leave blank if not applicable.
          </p>

          {[
            { name: "IELTS", placeholder: "e.g. 7.5", step: "0.5", min: "0", max: "9" },
            { name: "TOEFL", placeholder: "e.g. 100", step: "1", min: "0", max: "120" },
            { name: "PTE", placeholder: "e.g. 65", step: "1", min: "0", max: "90" },
            { name: "CELPIP", placeholder: "e.g. 9", step: "1", min: "0", max: "12" },
          ].map((test) => (
            <div key={test.name}>
              <label className="block text-sm font-medium text-slate-700 mb-1.5">
                {test.name} Score
              </label>
              <input
                type="number"
                value={profile.language_scores?.[test.name] || ""}
                onChange={(e) => {
                  const scores = { ...(profile.language_scores || {}) };
                  if (e.target.value) {
                    scores[test.name] = parseFloat(e.target.value);
                  } else {
                    delete scores[test.name];
                  }
                  update("language_scores", scores);
                }}
                className="input"
                placeholder={test.placeholder}
                step={test.step}
                min={test.min}
                max={test.max}
              />
            </div>
          ))}
        </div>
      )}

      {/* Step 4: Goals */}
      {step === 4 && (
        <div className="card p-6 space-y-5">
          <h2 className="text-lg font-semibold text-slate-900">Your Immigration Goals</h2>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-2">
              Destination Countries (select all that interest you)
            </label>
            <div className="grid grid-cols-2 gap-2">
              {DESTINATIONS.map((dest) => {
                const selected = profile.destination_countries?.includes(dest.code);
                return (
                  <button
                    key={dest.code}
                    type="button"
                    onClick={() => {
                      const current = profile.destination_countries || [];
                      const updated = selected
                        ? current.filter((c) => c !== dest.code)
                        : [...current, dest.code];
                      update("destination_countries", updated);
                    }}
                    className={`px-3 py-2 rounded-lg text-sm font-medium border transition-colors text-left ${
                      selected
                        ? "bg-brand-50 border-brand-300 text-brand-700"
                        : "bg-white border-slate-200 text-slate-600 hover:bg-slate-50"
                    }`}
                  >
                    {dest.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-2">
              Primary Purpose
            </label>
            <div className="grid grid-cols-2 gap-2">
              {PURPOSES.map((p) => (
                <button
                  key={p.value}
                  type="button"
                  onClick={() => update("visa_purpose", p.value)}
                  className={`px-3 py-2 rounded-lg text-sm font-medium border transition-colors text-left ${
                    profile.visa_purpose === p.value
                      ? "bg-brand-50 border-brand-300 text-brand-700"
                      : "bg-white border-slate-200 text-slate-600 hover:bg-slate-50"
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Navigation */}
      <div className="flex items-center justify-between">
        <button
          type="button"
          onClick={() => setStep((s) => Math.max(1, s - 1))}
          disabled={step === 1}
          className="btn-secondary disabled:opacity-40"
        >
          <ChevronLeft className="w-4 h-4" />
          Back
        </button>

        {step < STEPS.length ? (
          <button
            type="button"
            onClick={() => setStep((s) => Math.min(STEPS.length, s + 1))}
            className="btn-primary"
          >
            Next
            <ChevronRight className="w-4 h-4" />
          </button>
        ) : (
          <button
            type="submit"
            disabled={saving || !profile.email}
            className="btn-primary"
          >
            {saving ? (
              <>
                <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                Saving…
              </>
            ) : (
              <>
                <Save className="w-4 h-4" />
                Save Profile
              </>
            )}
          </button>
        )}
      </div>
    </form>
  );
}
