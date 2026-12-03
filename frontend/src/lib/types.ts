// TypeScript interfaces for VisaPath

export type VisaCategory = "immigrant" | "non_immigrant";
export type VisaSubcategory = "work" | "study" | "tourist" | "pr" | "family" | "nomad" | "transit";
export type EducationLevel = "none" | "high_school" | "diploma" | "bachelor" | "master" | "phd";

export interface Visa {
  id: string;
  country: string;
  visa_code: string;
  visa_name: string;
  category: VisaCategory;
  subcategory: VisaSubcategory;
  description: string | null;
  duration_months: number | null;
  is_renewable: boolean;
  leads_to_pr: boolean;
  processing_days_min: number | null;
  processing_days_max: number | null;
  quota_annual: number | null;
  source_url: string | null;
  last_scraped: string | null;
  is_active: boolean;
  created_at: string;
}

export interface Requirement {
  id: string;
  visa_id: string;
  min_age: number | null;
  max_age: number | null;
  min_education: EducationLevel | null;
  min_experience_yrs: number | null;
  language_min_score: Record<string, number> | null;
  min_funds_usd: number | null;
  eligible_nationalities: string[] | null;
  ineligible_nationalities: string[] | null;
  required_documents: { items: string[] } | null;
  occupation_codes: string[] | null;
  sponsor_required: boolean;
  job_offer_required: boolean;
  points_minimum: number | null;
  medical_required: boolean;
  police_clearance: boolean;
}

export interface Fee {
  id: string;
  visa_id: string;
  fee_type: string;
  amount: number;
  currency: string;
  amount_usd: number | null;
  is_refundable: boolean;
  who_pays: "applicant" | "sponsor" | "employer";
  notes: string | null;
  effective_date: string | null;
  source_url: string | null;
}

export interface VisaWithDetails extends Visa {
  requirements: Requirement[];
  fees: Fee[];
}

export interface VisaSearchResponse {
  total: number;
  page: number;
  page_size: number;
  results: Visa[];
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: Date;
  metadata?: {
    intent?: string;
    sources?: string[];
    visa_results?: VisaResult[];
  };
}

export interface VisaResult {
  id: string;
  visa_code: string;
  visa_name: string;
  country: string;
  subcategory: VisaSubcategory;
  processing_days_min: number | null;
  processing_days_max: number | null;
  source_url: string | null;
  last_scraped: string | null;
  similarity?: number;
}

export interface UserProfile {
  id?: string;
  email?: string;
  nationality?: string;
  age?: number;
  education?: EducationLevel;
  experience_yrs?: number;
  language_scores?: Record<string, number>;
  funds_usd?: number;
  occupation?: string;
  destination_countries?: string[];
  visa_purpose?: string;
  saved_visas?: string[];
}

export interface EligibilityResult {
  visa_id: string;
  score: number;
  is_eligible: boolean;
  met_criteria: string[];
  unmet_criteria: string[];
  suggestions: string[];
}

export interface HealthStatus {
  status: string;
  version: string;
  database: string;
  redis: string;
  timestamp: string;
}

export interface Country {
  code: string;
  name: string;
  flag: string;
  visa_count: number;
}

export const COUNTRIES: Country[] = [
  { code: "USA", name: "United States", flag: "🇺🇸", visa_count: 5 },
  { code: "CAN", name: "Canada", flag: "🇨🇦", visa_count: 4 },
  { code: "GBR", name: "United Kingdom", flag: "🇬🇧", visa_count: 4 },
  { code: "AUS", name: "Australia", flag: "🇦🇺", visa_count: 5 },
  { code: "DEU", name: "Germany", flag: "🇩🇪", visa_count: 0 },
];

export const SUBCATEGORY_LABELS: Record<VisaSubcategory, string> = {
  work: "Work",
  study: "Study",
  tourist: "Tourist",
  pr: "Permanent Residence",
  family: "Family",
  nomad: "Digital Nomad",
  transit: "Transit",
};

export const SUBCATEGORY_COLORS: Record<VisaSubcategory, string> = {
  work: "bg-blue-100 text-blue-800",
  study: "bg-purple-100 text-purple-800",
  tourist: "bg-green-100 text-green-800",
  pr: "bg-yellow-100 text-yellow-800",
  family: "bg-pink-100 text-pink-800",
  nomad: "bg-orange-100 text-orange-800",
  transit: "bg-gray-100 text-gray-800",
};
