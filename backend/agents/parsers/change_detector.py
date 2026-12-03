"""ChangeDetectorAgent: field-level diff between old and new visa data, logs to changelog."""
import logging
import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from database.models import Changelog, ChangelogSeverity, Visa

logger = logging.getLogger(__name__)

# Fields that trigger a "critical" severity change
CRITICAL_FIELDS = {"fees", "processing_days_min", "processing_days_max", "is_active", "quota_annual"}

# Fields that trigger "warning"
WARNING_FIELDS = {"requirements", "duration_months", "leads_to_pr", "is_renewable"}


class ChangeDetectorAgent:
    """
    Compares newly scraped visa data against the current database record.
    Logs field-level changes to the changelog table.
    Returns a list of detected changes.
    """

    async def detect_and_log(
        self,
        session: AsyncSession,
        visa: Visa,
        new_data: dict[str, Any],
        source_url: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """
        Detect changes between the DB visa record and new scraped data.
        Writes Changelog entries for each changed field.
        Returns list of change dicts.
        """
        changes: list[dict[str, Any]] = []
        fields_to_check = [
            "description",
            "duration_months",
            "is_renewable",
            "leads_to_pr",
            "processing_days_min",
            "processing_days_max",
            "quota_annual",
            "is_active",
        ]

        for field in fields_to_check:
            old_val = getattr(visa, field, None)
            new_val = new_data.get(field)

            if new_val is None:
                continue

            if old_val != new_val:
                severity = self._determine_severity(field)
                change = {
                    "field": field,
                    "old_value": old_val,
                    "new_value": new_val,
                    "severity": severity,
                }
                changes.append(change)

                # Write to changelog
                entry = Changelog(
                    id=uuid.uuid4(),
                    visa_id=visa.id,
                    field_changed=field,
                    old_value={"value": str(old_val) if old_val is not None else None},
                    new_value={"value": str(new_val) if new_val is not None else None},
                    changed_at=datetime.utcnow(),
                    detected_by="ChangeDetectorAgent",
                    source_url=source_url or visa.source_url,
                    severity=severity,
                )
                session.add(entry)

        # Check for fee changes (compare fee totals)
        old_fees = visa.fees if hasattr(visa, "fees") and visa.fees else []
        new_fees = new_data.get("fees", [])

        if old_fees and new_fees:
            old_total = sum(f.amount_usd or f.amount for f in old_fees)
            new_total = sum(f.get("amount_usd") or f.get("amount", 0) for f in new_fees)

            if abs(old_total - new_total) > 0.01:
                entry = Changelog(
                    id=uuid.uuid4(),
                    visa_id=visa.id,
                    field_changed="fees",
                    old_value={"total_usd": old_total},
                    new_value={"total_usd": new_total},
                    changed_at=datetime.utcnow(),
                    detected_by="ChangeDetectorAgent",
                    source_url=source_url or visa.source_url,
                    severity=ChangelogSeverity.critical,
                )
                session.add(entry)
                changes.append({
                    "field": "fees",
                    "old_value": old_total,
                    "new_value": new_total,
                    "severity": ChangelogSeverity.critical,
                })

        if changes:
            await session.flush()
            logger.info(
                "Detected %d changes for visa %s (%s)",
                len(changes), visa.visa_code, visa.id
            )

        return changes

    def diff_dicts(
        self,
        old: dict[str, Any],
        new: dict[str, Any],
        ignore_keys: Optional[set[str]] = None,
    ) -> list[dict[str, Any]]:
        """
        Pure dict diff — returns list of changed field dicts.
        Useful for comparing scraped data before DB write.
        """
        ignore = ignore_keys or {"last_scraped", "created_at", "updated_at"}
        changes = []

        all_keys = set(old.keys()) | set(new.keys())
        for key in all_keys:
            if key in ignore:
                continue
            old_val = old.get(key)
            new_val = new.get(key)
            if old_val != new_val:
                changes.append({
                    "field": key,
                    "old_value": old_val,
                    "new_value": new_val,
                    "severity": self._determine_severity(key),
                })

        return changes

    def _determine_severity(self, field: str) -> ChangelogSeverity:
        if field in CRITICAL_FIELDS:
            return ChangelogSeverity.critical
        if field in WARNING_FIELDS:
            return ChangelogSeverity.warning
        return ChangelogSeverity.info
