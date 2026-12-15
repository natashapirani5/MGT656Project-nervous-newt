"""Out-of-date detection for the trip page (#21).

The trip page shows a snapshot. While it's open, other members can approve, suggest, or
RSVP. To notice, the page keeps a short "version" code of the trip's state from when it was
rendered, and:

- every 30 seconds (only while the tab is visible) asks `trip_version` whether that code is
  still current; if not, the "This page is out of date" banner appears;
- sends the code with each of its own htmx actions (header `X-Trip-Version`, added by
  static/js/live.js). The action's answer carries the new code, so the person's own changes
  never set off the banner, but if someone else had already changed the trip, the banner
  shows, because the action only refreshed one part of the page.

The version is a hash of the rows the page displays, so no extra database column or
migration is needed, and rejected/withdrawn suggestions (which are deleted) still count.
"""

import functools
import hashlib

from django.http import HttpResponse
from django.template.loader import render_to_string

from .models import Availability, ItineraryItem, Membership, Trip

HEADER = "X-Trip-Version"
POLL_SECONDS = 30


def trip_version(trip):
    """A short code that changes whenever anything shown on the trip page changes."""
    parts = [
        (trip.destination, trip.description, trip.start_date, trip.end_date, trip.budget),
        list(
            ItineraryItem.objects.filter(trip=trip)
            .order_by("pk")
            .values_list(
                "pk",
                "kind",
                "status",
                "target_id",
                "title",
                "date",
                "time",
                "location",
                "notes",
            )
        ),
        list(
            Membership.objects.filter(trip=trip)
            .order_by("pk")
            .values_list("pk", "role", "rsvp", "rsvp_condition")
        ),
        list(
            Availability.objects.filter(membership__trip=trip)
            .order_by("membership_id", "date")
            .values_list("membership_id", "date", "is_available")
        ),
    ]
    return hashlib.sha256(repr(parts).encode()).hexdigest()[:16]


def render_watch(request, trip, version, stale=False, oob=False):
    """The page's watcher element (templates/trips/_trip_watch.html), as HTML."""
    context = {
        "trip": trip,
        "version": version,
        "stale": stale,
        "oob": oob,
        "poll_seconds": POLL_SECONDS,
    }
    return render_to_string("trips/_trip_watch.html", context, request=request)


def tracks_version(view):
    """For htmx actions on a trip page: add the watcher, with the new version code, to the
    view's answer, and show the banner if the page was already out of date beforehand.

    Only touches htmx answers that swap in HTML (status 200); redirects, errors and normal
    form posts pass through unchanged.
    """

    @functools.wraps(view)
    def wrapper(request, pk, *args, **kwargs):
        seen = request.headers.get(HEADER)
        trip = Trip.objects.filter(pk=pk).first()
        member = (
            trip is not None
            and request.user.is_authenticated
            and request.method == "POST"
            and request.headers.get("HX-Request") == "true"
            and trip.is_member(request.user)
        )
        before = trip_version(trip) if member else None
        response = view(request, pk, *args, **kwargs)
        if member and response.status_code == 200 and isinstance(response, HttpResponse):
            stale = bool(seen) and seen != before
            # Once stale, keep the page's old code so the banner stays until a refresh.
            version = seen if stale else trip_version(trip)
            response.content += render_watch(request, trip, version, stale, oob=True).encode()
        return response

    return wrapper
