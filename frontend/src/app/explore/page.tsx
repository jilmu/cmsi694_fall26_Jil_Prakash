"use client";

import { useEffect, useState } from "react";
import { listVisas } from "@/lib/api";
import type { Visa, VisaSubcategory } from "@/lib/types";
import { COUNTRIES, SUBCATEGORY_COLORS, SUBCATEGORY_LABELS } from "@/lib/types";
import CountryGrid from "@/components/explore/CountryGrid";
import VisaDetailPanel from "@/components/explore/VisaDetailPanel";

const FILTER_OPTIONS: Array<{ label: string; value: VisaSubcategory | "all" }> = [
  { label: "All", value: "all" },
  { label: "Work", value: "work" },
  { label: "Study", value: "study" },
  { label: "Permanent Residence", value: "pr" },
  { label: "Digital Nomad", value: "nomad" },
  { label: "Family", value: "family" },
];

export default function ExplorePage() {
  const [selectedCountry, setSelectedCountry] = useState<string | null>(null);
  const [activeFilter, setActiveFilter] = useState<VisaSubcategory | "all">("all");
  const [visas, setVisas] = useState<Visa[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedVisa, setSelectedVisa] = useState<Visa | null>(null);

  useEffect(() => {
    if (selectedCountry) {
      loadVisas(selectedCountry, activeFilter);
    }
  }, [selectedCountry, activeFilter]);

  async function loadVisas(country: string, subcategory: VisaSubcategory | "all") {
    setLoading(true);
    setSelectedVisa(null);
    try {
      const response = await listVisas({
        country,
        subcategory: subcategory === "all" ? undefined : subcategory,
        page_size: 50,
      });
      setVisas(response.results);
    } catch (err) {
      console.error("Failed to load visas:", err);
      setVisas([]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="max-w-7xl mx-auto px-4 py-10">
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-3xl font-bold text-slate-900 mb-2">Explore Visas</h1>
        <p className="text-slate-600">
          Browse visa options by country. Click a country to see available visa types.
        </p>
      </div>

      {/* Country Grid */}
      <CountryGrid
        countries={COUNTRIES}
        selectedCountry={selectedCountry}
        onSelect={(code) => {
          setSelectedCountry(code);
          setActiveFilter("all");
        }}
      />

      {/* Filter Chips */}
      {selectedCountry && (
        <div className="mt-8">
          <div className="flex items-center gap-2 flex-wrap mb-6">
            <span className="text-sm text-slate-500 mr-2">Filter by:</span>
            {FILTER_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                onClick={() => setActiveFilter(opt.value)}
                className={`px-4 py-1.5 rounded-full text-sm font-medium transition-colors ${
                  activeFilter === opt.value
                    ? "bg-brand-600 text-white"
                    : "bg-white border border-slate-200 text-slate-600 hover:bg-slate-50"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          {/* Visa List + Detail Panel */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Visa List */}
            <div className="lg:col-span-1">
              <div className="space-y-2">
                {loading ? (
                  <div className="flex items-center justify-center py-12">
                    <div className="w-8 h-8 border-2 border-brand-600 border-t-transparent rounded-full animate-spin" />
                  </div>
                ) : visas.length === 0 ? (
                  <div className="text-center py-12 text-slate-500">
                    <p>No visas found for the selected filters.</p>
                    <p className="text-sm mt-1">Try changing the filter or selecting a different country.</p>
                  </div>
                ) : (
                  visas.map((visa) => (
                    <button
                      key={visa.id}
                      onClick={() => setSelectedVisa(visa)}
                      className={`w-full text-left card p-4 transition-all hover:shadow-md ${
                        selectedVisa?.id === visa.id ? "ring-2 ring-brand-500" : ""
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 mb-1">
                            <span className={`badge ${SUBCATEGORY_COLORS[visa.subcategory]}`}>
                              {SUBCATEGORY_LABELS[visa.subcategory]}
                            </span>
                          </div>
                          <h3 className="font-semibold text-slate-900 text-sm leading-tight">
                            {visa.visa_code} — {visa.visa_name}
                          </h3>
                          <p className="text-xs text-slate-500 mt-1">
                            {visa.processing_days_min && visa.processing_days_max
                              ? `${visa.processing_days_min}–${visa.processing_days_max} days`
                              : "Processing time varies"}
                          </p>
                        </div>
                        {visa.leads_to_pr && (
                          <span className="badge bg-green-100 text-green-700 text-xs whitespace-nowrap flex-shrink-0">
                            → PR
                          </span>
                        )}
                      </div>
                    </button>
                  ))
                )}
              </div>
            </div>

            {/* Detail Panel */}
            <div className="lg:col-span-2">
              {selectedVisa ? (
                <VisaDetailPanel visa={selectedVisa} />
              ) : (
                <div className="card p-12 text-center text-slate-400 h-full flex items-center justify-center">
                  <div>
                    <div className="w-16 h-16 bg-slate-100 rounded-full flex items-center justify-center mx-auto mb-4">
                      <span className="text-2xl">📋</span>
                    </div>
                    <p className="font-medium text-slate-600">Select a visa to see details</p>
                    <p className="text-sm mt-1">Click any visa from the list on the left</p>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {!selectedCountry && (
        <div className="mt-8 text-center py-16 text-slate-400">
          <div className="w-20 h-20 bg-slate-100 rounded-full flex items-center justify-center mx-auto mb-4">
            <span className="text-3xl">🌍</span>
          </div>
          <p className="text-lg font-medium text-slate-600">Select a country to browse visas</p>
          <p className="text-sm mt-1">Click any country card above to get started</p>
        </div>
      )}
    </div>
  );
}
