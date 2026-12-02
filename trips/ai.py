"""AI itinerary generation (#20) through OpenRouter. Server-side only.

The flow: build a prompt from the trip and its members' preferences, ask OpenRouter for
JSON in a fixed format, check it with Pydantic, and keep only valid items inside the trip
dates. Timeouts, outages, and unusable answers are retried once, then raise
AIItineraryError so the view can show one friendly message and save nothing.
"""

import datetime
import json
import logging
from dataclasses import dataclass

import httpx
from django.conf import settings
from django.utils import timezone
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .models import AIGeneration, Membership

logger = logging.getLogger(__name__)

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
TIMEOUT_SECONDS = 30
ATTEMPTS = 2  # the first try plus one retry
MAX_ITEMS = 60
MAX_ITEMS_PER_DAY = 4

FRIENDLY_ERROR = "We couldn't generate an itinerary right now. Please try again later."


class AIItineraryError(Exception):
    """Generation failed after the retry. The message is for logs, not for users."""


class AIItem(BaseModel):
    """One itinerary item in the format we ask the AI for."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    date: datetime.date
    time: datetime.time | None = None
    title: str = Field(min_length=1, max_length=200)
    location: str = Field(default="", max_length=200)
    notes: str = Field(default="", max_length=1000)

    @field_validator("time", mode="before")
    @classmethod
    def blank_time_is_none(cls, value):
        return None if value in ("", None) else value

    @field_validator("location", "notes", mode="before")
    @classmethod
    def none_is_blank(cls, value):
        return "" if value is None else value


# JSON schema sent to OpenRouter so the model answers in exactly this shape.
RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "itinerary",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "date": {"type": "string", "description": "YYYY-MM-DD"},
                            "time": {
                                "type": ["string", "null"],
                                "description": "24-hour HH:MM, or null",
                            },
                            "title": {"type": "string"},
                            "location": {"type": "string"},
                            "notes": {"type": "string"},
                        },
                        "required": ["date", "time", "title", "location", "notes"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["items"],
            "additionalProperties": False,
        },
    },
}


# ---------------------------------------------------------------- daily limit (#31)


@dataclass
class DailyUsage:
    used: int
    limit: int
    resets_at: datetime.datetime

    @property
    def remaining(self):
        return max(self.limit - self.used, 0)

    @property
    def reached(self):
        return self.used >= self.limit


def daily_usage(user, now=None):
    """How many successful generations `user` has made today (local time)."""
    now = timezone.localtime(now)
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    used = AIGeneration.objects.filter(user=user, created_at__gte=start_of_day).count()
    return DailyUsage(
        used=used,
        limit=settings.AI_DAILY_GENERATION_LIMIT,
        resets_at=start_of_day + datetime.timedelta(days=1),
    )


# ---------------------------------------------------------------- prompt


def _member_summaries(trip):
    """Anonymous preference summaries for everyone on the trip except people who said No.

    Names and emails are left out on purpose: the AI doesn't need them.
    """
    memberships = (
        trip.memberships.exclude(rsvp=Membership.Rsvp.NO)
        .select_related("user__profile")
        .order_by("pk")
    )
    lines = []
    for number, membership in enumerate(memberships, start=1):
        profile = getattr(membership.user, "profile", None)
        role = "organizer" if membership.role == Membership.Role.ORGANIZER else "participant"
        interests = (profile.interests if profile else "").strip() or "not given"
        preferences = (profile.trip_preferences if profile else "").strip() or "not given"
        lines.append(
            f"- Traveler {number} ({role}): interests: {interests}; trip preferences: {preferences}"
        )
    return lines


def build_messages(trip):
    days = (trip.end_date - trip.start_date).days + 1
    budget = f"${trip.budget:,.0f}" if trip.budget is not None else "not set"
    details = [
        f"Destination: {trip.destination}",
        f"Dates: {trip.start_date:%Y-%m-%d} to {trip.end_date:%Y-%m-%d} ({days} days)",
        f"Budget: {budget}",
    ]
    if trip.description.strip():
        details.append(f"About the trip: {trip.description.strip()}")
    details.append("Travelers:")
    details.extend(_member_summaries(trip))

    system = (
        "You plan group trips. Suggest a day-by-day itinerary that fits the whole group's "
        "interests, preferences, and budget. Answer only with JSON in the requested format. "
        f"Every item's date must be between the trip's first and last day (inclusive). "
        f"Suggest 2 to {MAX_ITEMS_PER_DAY} items per day and at most {MAX_ITEMS} items in "
        "total. Use 24-hour HH:MM times, or null if the time doesn't matter. Keep titles "
        "short; put practical tips in notes."
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "\n".join(details)},
    ]


# ---------------------------------------------------------------- calling OpenRouter


def _call_openrouter(messages):
    """One request to OpenRouter. Returns the model's text answer or raises AIItineraryError."""
    response = httpx.post(
        OPENROUTER_URL,
        headers={
            "Authorization": f"Bearer {settings.OPENROUTER_API_KEY}",
            "X-Title": "Travel Planner (MGT 656)",
        },
        json={
            "model": settings.OPENROUTER_MODEL,
            "messages": messages,
            "response_format": RESPONSE_FORMAT,
            "temperature": 0.7,
        },
        timeout=TIMEOUT_SECONDS,
    )
    if response.status_code >= 400:
        raise AIItineraryError(f"OpenRouter returned HTTP {response.status_code}")
    try:
        return response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise AIItineraryError("OpenRouter response had no message content") from exc


def _strip_code_fence(text):
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    return text.strip()


def parse_items(content, trip):
    """Turn the model's answer into valid AIItems inside the trip dates.

    Malformed items are skipped. Raises AIItineraryError if the answer isn't JSON in the
    expected shape or no usable items are left.
    """
    try:
        data = json.loads(_strip_code_fence(content or ""))
    except (TypeError, ValueError) as exc:
        raise AIItineraryError("AI answer was not valid JSON") from exc
    raw_items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(raw_items, list):
        raise AIItineraryError("AI answer had no list of items")

    items = []
    for raw in raw_items[:MAX_ITEMS]:
        try:
            item = AIItem.model_validate(raw)
        except ValidationError:
            continue
        if trip.start_date <= item.date <= trip.end_date:
            items.append(item)
    if not items:
        raise AIItineraryError("AI answer had no valid items within the trip dates")
    return items


def generate_itinerary(trip):
    """Ask the AI for an itinerary for `trip` (which must have start and end dates).

    Returns a list of AIItem. Retries once on timeouts, outages, and unusable answers;
    raises AIItineraryError if both attempts fail.
    """
    if not settings.OPENROUTER_API_KEY:
        logger.error("AI itinerary: OPENROUTER_API_KEY is not set")
        raise AIItineraryError("OPENROUTER_API_KEY is not set")

    messages = build_messages(trip)
    last_error = None
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return parse_items(_call_openrouter(messages), trip)
        except httpx.TimeoutException as exc:
            last_error = f"timed out after {TIMEOUT_SECONDS}s ({exc.__class__.__name__})"
        except httpx.HTTPError as exc:
            last_error = f"request failed ({exc.__class__.__name__})"
        except AIItineraryError as exc:
            last_error = str(exc)
        logger.warning(
            "AI itinerary attempt %s/%s for trip %s: %s", attempt, ATTEMPTS, trip.pk, last_error
        )
    raise AIItineraryError(last_error)
