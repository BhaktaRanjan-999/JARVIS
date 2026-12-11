"""Natural language date, time, and recurrence parser for JARVIS automation."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re
from typing import Optional


@dataclass
class ParseResult:
    """Result of parsing a natural language date/time/recurrence phrase."""
    success: bool
    target_datetime: Optional[datetime] = None
    target_iso_utc: Optional[str] = None
    target_display_local: Optional[str] = None
    recurrence_rule: Optional[str] = None
    is_recurring: bool = False
    is_ambiguous: bool = False
    clarification_prompt: Optional[str] = None
    remaining_text: str = ""


class NaturalTimeParser:
    """Parses relative offsets, absolute times, days of week, and recurrences."""

    WEEKDAYS = {
        "monday": 0, "mon": 0,
        "tuesday": 1, "tue": 1,
        "wednesday": 2, "wed": 2,
        "thursday": 3, "thu": 3,
        "friday": 4, "fri": 4,
        "saturday": 5, "sat": 5,
        "sunday": 6, "sun": 6,
    }

    def __init__(self, default_tz: Optional[timezone] = None):
        self.default_tz = default_tz

    def _get_now(self, reference_dt: Optional[datetime] = None) -> datetime:
        if reference_dt is not None:
            if reference_dt.tzinfo is None:
                # If naive, assume local timezone
                local_tz = datetime.now().astimezone().tzinfo
                return reference_dt.replace(tzinfo=local_tz)
            return reference_dt
        if self.default_tz:
            return datetime.now(self.default_tz)
        return datetime.now().astimezone()

    def parse(self, text: str, reference_dt: Optional[datetime] = None) -> ParseResult:
        """Parse natural language command text into datetime, recurrence, and task payload."""
        now = self._get_now(reference_dt)
        local_tz = now.tzinfo
        cleaned = text.strip()

        # 1. Ambiguity check: e.g. "at 5" without am/pm or context
        bare_hour_match = re.search(r"\bat\s+([1-9]|1[0-2])(?!\s*(?:[:\d]|am|pm|a\.m\.|p\.m\.))\b", cleaned, re.IGNORECASE)
        if bare_hour_match and not re.search(r"\b(morning|afternoon|evening|night)\b", cleaned, re.IGNORECASE):
            hour = int(bare_hour_match.group(1))
            return ParseResult(
                success=False,
                is_ambiguous=True,
                clarification_prompt=f"Did you mean {hour}:00 AM or {hour}:00 PM?",
                remaining_text=cleaned,
            )

        # 2. Relative offsets: "in X (seconds|minutes|hours|days)"
        rel_match = re.search(
            r"\bin\s+(\d+(?:\.\d+)?)\s*(second|sec|s|minute|min|m|hour|hr|h|day|d)s?\b",
            cleaned,
            re.IGNORECASE,
        )
        if rel_match:
            amount = float(rel_match.group(1))
            unit = rel_match.group(2).lower()

            delta: timedelta
            if unit in ("second", "sec", "s"):
                delta = timedelta(seconds=amount)
            elif unit in ("minute", "min", "m"):
                delta = timedelta(minutes=amount)
            elif unit in ("hour", "hr", "h"):
                delta = timedelta(hours=amount)
            elif unit in ("day", "d"):
                delta = timedelta(days=amount)
            else:
                delta = timedelta(minutes=amount)

            target_dt = now + delta
            # Remove matched relative phrase from text
            rem = cleaned[:rel_match.start()] + cleaned[rel_match.end():]
            rem = self._clean_remaining_text(rem)

            return self._build_result(target_dt, remaining=rem)

        # 3. Recurrence expressions:
        # 3a. "every X minutes/hours"
        rec_interval_match = re.search(
            r"\bevery\s+(\d+)\s*(minute|min|m|hour|hr|h)s?\b",
            cleaned,
            re.IGNORECASE,
        )
        if rec_interval_match:
            num = int(rec_interval_match.group(1))
            u = rec_interval_match.group(2).lower()
            if u in ("minute", "min", "m"):
                delta = timedelta(minutes=num)
                rule = f"interval:{num}m"
            else:
                delta = timedelta(hours=num)
                rule = f"interval:{num * 60}m"
            target_dt = now + delta
            rem = self._clean_remaining_text(cleaned[:rec_interval_match.start()] + cleaned[rec_interval_match.end():])
            return ParseResult(
                success=True,
                target_datetime=target_dt,
                target_iso_utc=target_dt.astimezone(timezone.utc).isoformat(),
                target_display_local=target_dt.strftime("%Y-%m-%d %I:%M %p"),
                recurrence_rule=rule,
                is_recurring=True,
                remaining_text=rem,
            )

        # 3b. "every weekday at <time>" or "every morning at <time>" or "daily at <time>"
        rec_daily_match = re.search(
            r"\b(every\s+day|daily|every\s+morning|every\s+weekday)\s*(?:at\s+)?(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\b",
            cleaned,
            re.IGNORECASE,
        )
        if rec_daily_match:
            period_type = rec_daily_match.group(1).lower()
            time_str = rec_daily_match.group(2)
            parsed_hour, parsed_minute = self._parse_clock_time(time_str)

            target_dt = now.replace(hour=parsed_hour, minute=parsed_minute, second=0, microsecond=0)
            if target_dt <= now:
                target_dt += timedelta(days=1)

            is_weekday = "weekday" in period_type
            if is_weekday:
                # If target falls on weekend, shift to Monday
                while target_dt.weekday() >= 5:
                    target_dt += timedelta(days=1)
                rule = f"weekday:{parsed_hour:02d}:{parsed_minute:02d}"
            else:
                rule = f"daily:{parsed_hour:02d}:{parsed_minute:02d}"

            rem = self._clean_remaining_text(cleaned[:rec_daily_match.start()] + cleaned[rec_daily_match.end():])
            return ParseResult(
                success=True,
                target_datetime=target_dt,
                target_iso_utc=target_dt.astimezone(timezone.utc).isoformat(),
                target_display_local=target_dt.strftime("%Y-%m-%d %I:%M %p"),
                recurrence_rule=rule,
                is_recurring=True,
                remaining_text=rem,
            )

        # 3c. "every Monday/Tuesday/... at <time>"
        weekday_names = "|".join(self.WEEKDAYS.keys())
        rec_day_match = re.search(
            rf"\bevery\s+({weekday_names})\s*(?:at\s+)?(\d{{1,2}}(?::\d{{2}})?\s*(?:am|pm)?)\b",
            cleaned,
            re.IGNORECASE,
        )
        if rec_day_match:
            wname = rec_day_match.group(1).lower()
            target_weekday = self.WEEKDAYS[wname]
            time_str = rec_day_match.group(2)
            parsed_hour, parsed_minute = self._parse_clock_time(time_str)

            days_ahead = (target_weekday - now.weekday()) % 7
            target_dt = now.replace(hour=parsed_hour, minute=parsed_minute, second=0, microsecond=0)
            target_dt += timedelta(days=days_ahead)
            if target_dt <= now:
                target_dt += timedelta(days=7)

            rule = f"weekly:{wname[:3]}:{parsed_hour:02d}:{parsed_minute:02d}"
            rem = self._clean_remaining_text(cleaned[:rec_day_match.start()] + cleaned[rec_day_match.end():])
            return ParseResult(
                success=True,
                target_datetime=target_dt,
                target_iso_utc=target_dt.astimezone(timezone.utc).isoformat(),
                target_display_local=target_dt.strftime("%Y-%m-%d %I:%M %p"),
                recurrence_rule=rule,
                is_recurring=True,
                remaining_text=rem,
            )

        # 4. "tomorrow [morning/evening/afternoon] [at <time>]"
        tomorrow_match = re.search(
            r"\btomorrow(?:\s+(morning|afternoon|evening|night))?(?:\s+at\s+(\d{1,2}(?::\d{2})?\s*(?:am|pm)?))?\b",
            cleaned,
            re.IGNORECASE,
        )
        if tomorrow_match:
            tod = tomorrow_match.group(1)
            time_part = tomorrow_match.group(2)
            if time_part:
                h, m = self._parse_clock_time(time_part)
            elif tod:
                h, m = self._tod_to_hour_minute(tod.lower())
            else:
                h, m = 9, 0  # Default 9:00 AM tomorrow

            target_dt = (now + timedelta(days=1)).replace(hour=h, minute=m, second=0, microsecond=0)
            rem = self._clean_remaining_text(cleaned[:tomorrow_match.start()] + cleaned[tomorrow_match.end():])
            return self._build_result(target_dt, remaining=rem)

        # 5. "tonight [at <time>]"
        tonight_match = re.search(
            r"\btonight(?:\s+at\s+(\d{1,2}(?::\d{2})?\s*(?:am|pm)?))?\b",
            cleaned,
            re.IGNORECASE,
        )
        if tonight_match:
            time_part = tonight_match.group(1)
            if time_part:
                h, m = self._parse_clock_time(time_part)
            else:
                h, m = 20, 0  # 8:00 PM tonight
            target_dt = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if target_dt <= now:
                target_dt += timedelta(days=1)
            rem = self._clean_remaining_text(cleaned[:tonight_match.start()] + cleaned[tonight_match.end():])
            return self._build_result(target_dt, remaining=rem)

        # 6. Specific weekday: "(this|next|on)? Monday/Tuesday/... at <time>"
        specific_day_match = re.search(
            rf"\b(?:(this|next|on)\s+)?({weekday_names})\s*(?:at\s+)?(\d{{1,2}}(?::\d{{2}})?\s*(?:am|pm)?)\b",
            cleaned,
            re.IGNORECASE,
        )
        if specific_day_match:
            modifier = (specific_day_match.group(1) or "").lower()
            wname = specific_day_match.group(2).lower()
            target_weekday = self.WEEKDAYS[wname]
            time_str = specific_day_match.group(3)
            parsed_hour, parsed_minute = self._parse_clock_time(time_str)

            days_ahead = (target_weekday - now.weekday()) % 7
            if days_ahead == 0 and modifier == "next":
                days_ahead = 7
            elif days_ahead == 0:
                # Same weekday: check if time already passed today
                test_dt = now.replace(hour=parsed_hour, minute=parsed_minute, second=0, microsecond=0)
                if test_dt <= now:
                    days_ahead = 7

            target_dt = (now + timedelta(days=days_ahead)).replace(
                hour=parsed_hour, minute=parsed_minute, second=0, microsecond=0
            )
            rem = self._clean_remaining_text(cleaned[:specific_day_match.start()] + cleaned[specific_day_match.end():])
            return self._build_result(target_dt, remaining=rem)

        # 7. Standard clock time: "at 9 AM", "at 14:30", "at 9:00 PM"
        at_time_match = re.search(
            r"\bat\s+(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\b",
            cleaned,
            re.IGNORECASE,
        )
        if at_time_match:
            time_str = at_time_match.group(1)
            parsed_hour, parsed_minute = self._parse_clock_time(time_str)
            target_dt = now.replace(hour=parsed_hour, minute=parsed_minute, second=0, microsecond=0)
            if target_dt <= now:
                # Time already passed today -> schedule for tomorrow
                target_dt += timedelta(days=1)
            rem = self._clean_remaining_text(cleaned[:at_time_match.start()] + cleaned[at_time_match.end():])
            return self._build_result(target_dt, remaining=rem)

        # 8. ISO timestamp fallback: "2026-10-01 14:00" or "2026-10-01T14:00:00"
        iso_match = re.search(r"\b(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?)\b", cleaned)
        if iso_match:
            raw_iso = iso_match.group(1).replace(" ", "T")
            try:
                parsed_dt = datetime.fromisoformat(raw_iso)
                if parsed_dt.tzinfo is None:
                    parsed_dt = parsed_dt.replace(tzinfo=local_tz)
                rem = self._clean_remaining_text(cleaned[:iso_match.start()] + cleaned[iso_match.end():])
                return self._build_result(parsed_dt, remaining=rem)
            except Exception:
                pass

        # Could not extract any valid time expression
        return ParseResult(
            success=False,
            remaining_text=cleaned,
        )

    def _parse_clock_time(self, time_str: str) -> tuple[int, int]:
        """Parse time string like '9 AM', '9:30pm', '14:00', '11' into (hour, minute)."""
        time_str = time_str.strip().lower()
        is_pm = "pm" in time_str or "p.m." in time_str
        is_am = "am" in time_str or "a.m." in time_str

        # Remove am/pm indicators
        digits_part = re.sub(r"[a-z\.]", "", time_str).strip()
        parts = digits_part.split(":")
        hour = int(parts[0])
        minute = int(parts[1]) if len(parts) > 1 else 0

        if is_pm and hour < 12:
            hour += 12
        elif is_am and hour == 12:
            hour = 0
        elif not is_am and not is_pm:
            # If user said "at 14" or "at 8" without AM/PM
            # If hour < 7, default to PM (e.g. at 5 -> 17:00), otherwise keep as is
            if hour <= 6:
                hour += 12

        return hour, minute

    def _tod_to_hour_minute(self, tod: str) -> tuple[int, int]:
        if tod == "morning":
            return 9, 0
        elif tod == "afternoon":
            return 14, 0
        elif tod in ("evening", "night"):
            return 20, 0
        return 9, 0

    def _clean_remaining_text(self, text: str) -> str:
        """Strip filler words like 'remind me to', 'remind me', 'schedule', 'set reminder to'."""
        cleaned = re.sub(
            r"^(?:remind\s+me(?:\s+to)?|set\s+(?:a\s+)?reminder(?:\s+to)?|create\s+(?:a\s+)?task(?:\s+to)?)\s*",
            "",
            text,
            flags=re.IGNORECASE,
        )
        # Also clean trailing/leading prepositions like 'to', 'for', 'about'
        cleaned = re.sub(r"^(?:to|for|about)\s+", "", cleaned.strip(), flags=re.IGNORECASE)
        cleaned = re.sub(r"\s+(?:to|for|about)$", "", cleaned.strip(), flags=re.IGNORECASE)
        return cleaned.strip()

    def _build_result(self, target_dt: datetime, remaining: str = "") -> ParseResult:
        return ParseResult(
            success=True,
            target_datetime=target_dt,
            target_iso_utc=target_dt.astimezone(timezone.utc).isoformat(),
            target_display_local=target_dt.strftime("%Y-%m-%d %I:%M %p"),
            is_recurring=False,
            remaining_text=remaining,
        )
