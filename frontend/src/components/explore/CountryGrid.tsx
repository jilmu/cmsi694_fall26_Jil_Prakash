"use client";

import type { Country } from "@/lib/types";

interface CountryGridProps {
  countries: Country[];
  selectedCountry: string | null;
  onSelect: (code: string) => void;
}

export default function CountryGrid({
  countries,
  selectedCountry,
  onSelect,
}: CountryGridProps) {
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-4">
      {countries.map((country) => (
        <button
          key={country.code}
          onClick={() => onSelect(country.code)}
          className={`card p-5 text-center transition-all hover:shadow-md active:scale-95 ${
            selectedCountry === country.code
              ? "ring-2 ring-brand-500 bg-brand-50 border-brand-200"
              : ""
          }`}
        >
          <div className="text-4xl mb-2">{country.flag}</div>
          <div className="font-semibold text-slate-900 text-sm">{country.name}</div>
          {country.visa_count > 0 && (
            <div className="text-xs text-slate-500 mt-1">
              {country.visa_count} visa types
            </div>
          )}
        </button>
      ))}
    </div>
  );
}
