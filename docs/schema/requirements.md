# Requirements knowledge base schema (Sprint 2)

This dataset holds source-linked visa requirements. Every row cites the official government page it came from and the date that page was last checked.

- ORM model: `VisaRequirement` in [`backend/database/models.py`](../../backend/database/models.py)
- Validation rules: [`backend/schemas/requirements.py`](../../backend/schemas/requirements.py)
- Data files, the source of truth kept in git: [`backend/data/requirements/`](../../backend/data/requirements/)

## Table `visa_requirements`

| Column          | Type                       | Null | Notes |
|-----------------|----------------------------|------|-------|
| `id`            | `UUID` PK                  | no   | |
| `visa_type`     | enum `visatype` (indexed)  | no   | `F-1`, `H-1B` (added in Sprint 3; `init_db` adds new enum values to existing databases). |
| `category`      | enum `requirementcategory` | no   | `eligibility`, `document`, `process_step`. A visa type has many entries in each category. |
| `slug`          | `VARCHAR(80)`              | no   | Stable key, e.g. `form-i-20`. Unique per visa type. |
| `title`         | `VARCHAR(120)`             | no   | Short label. |
| `text`          | `TEXT`                     | no   | Plain-language explanation, up to 600 characters. |
| `purpose`       | `TEXT`                     | documents only | Why the document is needed. Required for documents, NULL for everything else. |
| `step_order`    | `INTEGER`                  | steps only | 1, 2, 3, … with no gaps. Required for process steps, NULL for everything else. |
| `source_url`    | `VARCHAR`                  | no   | Official page. Must be `https://` on a `.gov` domain. |
| `source_title`  | `VARCHAR`                  | no   | Title of the source page. |
| `verified_date` | `DATE`                     | no   | When the entry was last checked against the source. Cannot be in the future. |
| `created_at`    | `TIMESTAMP`                | no   | UTC; set when the row is loaded. |

**Database constraints:**
- unique (`visa_type`, `slug`)
- unique (`visa_type`, `category`, `step_order`)
- CHECK: only documents have a `purpose`
- CHECK: only process steps have a `step_order`, and it is at least 1
- CHECK: `source_url` starts with `https://`

Validation runs before loading and also rejects:
- a non-`.gov` source or a future date
- duplicate slugs, or duplicate titles within a category
- gaps in step numbering
- a data file that is missing one of the three categories

## Data file format (`data/requirements/<visa>.json`)

```json
{
  "visa_type": "F-1",
  "entries": [
    {
      "slug": "form-i-20",
      "category": "document",
      "title": "Form I-20",
      "text": "…",
      "purpose": "…",
      "source_url": "https://…gov/…",
      "source_title": "…",
      "verified_date": "2026-10-12"
    }
  ]
}
```

## Commands (run from `backend/`)

| Command | What it does |
|---------|--------------|
| `.venv/bin/python -m scripts.check_citations` | Fails (exit 1) if any entry is missing a `.gov` source, a source title, or a valid verified date. |
| `.venv/bin/python -m scripts.check_citations --db` | Runs the same check on the rows loaded in the database. |
| `.venv/bin/python -m scripts.load_requirements` | Validates the data files, then replaces each visa type's rows in one transaction. Safe to re-run. |

## API

| Method | Path | Result |
|--------|------|--------|
| `GET` | `/api/requirements` | Supported visa types with entry counts. |
| `GET` | `/api/requirements/{visa_type}` | Returns `200 {visa_type, eligibility[], documents[], process_steps[], counts, last_verified}`. Steps are in order, and every item includes `source_url`, `source_title` and `verified_date`. Spellings like `F-1`, `f1` and `F1` all work. |

Errors from `GET /api/requirements/{visa_type}` return `404`:
- an unsupported type returns "Unsupported visa type …"
- a supported type with no rows loaded returns "No requirements loaded for F-1"
