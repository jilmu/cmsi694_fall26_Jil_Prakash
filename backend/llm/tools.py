"""All 9 LLM tool definitions for the VisaPath Claude agent."""
from typing import Any

# ---------------------------------------------------------------------------
# Tool definitions (Anthropic tool_choice format)
# ---------------------------------------------------------------------------

VISA_TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_visa_db",
        "description": (
            "Search the VisaPath database for visa records. "
            "ALWAYS call this before answering any visa-related question. "
            "Returns matching visa rows with full details including fees and requirements."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "country": {
                    "type": "string",
                    "description": "ISO 3166-1 alpha-3 country code (e.g. 'USA', 'CAN', 'GBR', 'AUS'). Optional.",
                },
                "visa_type": {
                    "type": "string",
                    "description": "Specific visa code or name (e.g. 'H-1B', 'Express Entry', 'Skilled Worker'). Optional.",
                },
                "category": {
                    "type": "string",
                    "enum": ["immigrant", "non_immigrant"],
                    "description": "Visa category. Optional.",
                },
                "subcategory": {
                    "type": "string",
                    "enum": ["work", "study", "tourist", "pr", "family", "nomad", "transit"],
                    "description": "Visa subcategory. Optional.",
                },
                "user_nationality": {
                    "type": "string",
                    "description": "ISO 3166-1 alpha-2 nationality code of the applicant (e.g. 'IN', 'NG'). Optional — used to filter eligible visas.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Max results to return. Default 10.",
                    "default": 10,
                },
            },
            "required": [],
        },
    },
    {
        "name": "check_eligibility",
        "description": (
            "Check how eligible a user is for a specific visa. "
            "Returns a 0-100 eligibility score, met criteria, unmet criteria, and improvement suggestions."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "visa_id": {
                    "type": "string",
                    "description": "UUID of the visa to check eligibility for.",
                },
                "user_profile": {
                    "type": "object",
                    "description": "User profile JSON with fields: nationality, age, education, experience_yrs, language_scores, funds_usd, occupation.",
                    "properties": {
                        "nationality": {"type": "string"},
                        "age": {"type": "integer"},
                        "education": {
                            "type": "string",
                            "enum": ["none", "high_school", "diploma", "bachelor", "master", "phd"],
                        },
                        "experience_yrs": {"type": "integer"},
                        "language_scores": {"type": "object"},
                        "funds_usd": {"type": "number"},
                        "occupation": {"type": "string"},
                    },
                },
            },
            "required": ["visa_id", "user_profile"],
        },
    },
    {
        "name": "get_doc_checklist",
        "description": (
            "Get the ordered document checklist for a specific visa. "
            "Returns a prioritized list of required documents with descriptions."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "visa_id": {
                    "type": "string",
                    "description": "UUID of the visa.",
                },
            },
            "required": ["visa_id"],
        },
    },
    {
        "name": "semantic_search",
        "description": (
            "Search for visas using semantic similarity. "
            "Useful when the user describes what they want in natural language instead of naming a specific visa. "
            "Returns the top-K most semantically similar visas."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query_text": {
                    "type": "string",
                    "description": "Natural language description of the desired visa type or situation.",
                },
                "top_k": {
                    "type": "integer",
                    "description": "Number of results to return. Default 5.",
                    "default": 5,
                },
                "country_filter": {
                    "type": "string",
                    "description": "Optional ISO 3166-1 alpha-3 country code to filter results.",
                },
            },
            "required": ["query_text"],
        },
    },
    {
        "name": "compare_visas",
        "description": (
            "Compare multiple visas side-by-side. "
            "Returns a structured comparison table of requirements, fees, processing times, and benefits."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "visa_id_list": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of visa UUIDs to compare (2-6 visas).",
                    "minItems": 2,
                    "maxItems": 6,
                },
            },
            "required": ["visa_id_list"],
        },
    },
    {
        "name": "analyze_rejection",
        "description": (
            "Analyze a visa rejection letter and provide actionable guidance. "
            "Returns likely denial reasons, missing evidence, and reapplication steps."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "denial_letter_text": {
                    "type": "string",
                    "description": "Full text of the visa denial letter.",
                },
                "country": {
                    "type": "string",
                    "description": "ISO 3166-1 alpha-3 country code that issued the denial.",
                },
                "visa_type": {
                    "type": "string",
                    "description": "The visa type that was denied.",
                },
            },
            "required": ["denial_letter_text", "country", "visa_type"],
        },
    },
    {
        "name": "get_timeline",
        "description": (
            "Get the processing timeline for a specific visa. "
            "Returns step-by-step stages with estimated durations."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "visa_id": {
                    "type": "string",
                    "description": "UUID of the visa.",
                },
            },
            "required": ["visa_id"],
        },
    },
    {
        "name": "draft_letter",
        "description": (
            "Draft a professional letter for a visa application (cover letter, financial declaration, employer support letter, etc.). "
            "Returns the drafted letter text with placeholders for personal details."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "user_profile": {
                    "type": "object",
                    "description": "User profile JSON.",
                },
                "visa_type": {
                    "type": "string",
                    "description": "Visa type the letter is for.",
                },
                "letter_type": {
                    "type": "string",
                    "enum": ["cover_letter", "financial_declaration", "employer_support", "personal_statement", "appeal_letter"],
                    "description": "Type of letter to draft.",
                },
            },
            "required": ["user_profile", "visa_type", "letter_type"],
        },
    },
    {
        "name": "save_to_profile",
        "description": (
            "Save or update user profile information. "
            "Use this when the user provides personal details that should be remembered for eligibility checking."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "user_id": {
                    "type": "string",
                    "description": "UUID of the user. If not known, omit to create a session-level profile.",
                },
                "profile_updates": {
                    "type": "object",
                    "description": "Profile fields to update.",
                    "properties": {
                        "nationality": {"type": "string"},
                        "age": {"type": "integer"},
                        "education": {"type": "string"},
                        "experience_yrs": {"type": "integer"},
                        "language_scores": {"type": "object"},
                        "funds_usd": {"type": "number"},
                        "occupation": {"type": "string"},
                        "destination_countries": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "visa_purpose": {"type": "string"},
                    },
                },
            },
            "required": ["profile_updates"],
        },
    },
]
