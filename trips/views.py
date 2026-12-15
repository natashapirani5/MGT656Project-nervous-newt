from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, F
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_POST

from friends.models import friends_of
from friends.templatetags.friend_tags import traveler_name

from . import ai, live
from .forms import (
    WISHLIST_DATALIST_ID,
    InviteForm,
    ItineraryItemForm,
    ProposeRemovalForm,
    RespondForm,
    TripForm,
    wishlist_destinations,
)
from .models import AIGeneration, Availability, ItineraryItem, Membership, Trip


def _get_member_trip(request, pk):
    """Return the trip if the user is on it; 404 otherwise so non-members can't probe."""
    trip = get_object_or_404(Trip, pk=pk)
    if not trip.is_member(request.user):
        raise Http404("Trip not found")
    return trip


def _get_organizer_trip(request, pk, action):
    """Return the trip if the user organizes it; 404 for non-members, 403 for participants."""
    trip = _get_member_trip(request, pk)
    if not trip.is_organizer(request.user):
        raise PermissionDenied(f"Only the trip's organizer can {action}.")
    return trip


def _get_participant_trip(request, pk):
    """Return the trip if the user is a participant; 404 for non-members, 403 for the organizer
    (who changes the itinerary directly instead of proposing)."""
    trip = _get_member_trip(request, pk)
    if trip.is_organizer(request.user):
        raise PermissionDenied(
            "Organizers change the itinerary directly; proposals are for participants."
        )
    return trip


def _get_approved_item(trip, item_pk):
    """An item in the trip's itinerary (not a proposal), or 404."""
    return get_object_or_404(
        ItineraryItem,
        pk=item_pk,
        trip=trip,
        kind=ItineraryItem.Kind.ADD,
        status=ItineraryItem.Status.APPROVED,
    )


def _form_context(request, form, **extra):
    return {
        "form": form,
        "wishlist": wishlist_destinations(request.user),
        "datalist_id": WISHLIST_DATALIST_ID,
        **extra,
    }


def _availability_by_day(trip, memberships):
    """For each trip day: who can make it, who can't, and how many haven't said (#16)."""
    days = trip.days()
    names = {m.pk: traveler_name(m.user) for m in memberships}
    answers = {day: {True: [], False: []} for day in days}
    rows = Availability.objects.filter(membership__trip=trip, date__in=days).order_by(
        "date", "membership_id"
    )
    for row in rows:
        answers[row.date][row.is_available].append(names[row.membership_id])
    total = len(memberships)
    summary = []
    for day in days:
        yes, no = answers[day][True], answers[day][False]
        summary.append(
            {
                "date": day,
                "available": yes,
                "unavailable": no,
                "available_count": len(yes),
                "unanswered_count": total - len(yes) - len(no),
                "total": total,
                "percent": round(100 * len(yes) / total) if total else 0,
            }
        )
    best = max((d["available_count"] for d in summary), default=0)
    for d in summary:
        d["is_best"] = best > 0 and d["available_count"] == best
    return summary


@login_required
def dashboard(request):
    """Upcoming trips, soonest first ("Dates TBD" last), with what needs the user's attention."""
    today = timezone.localdate()
    trips = list(
        Trip.objects.filter(memberships__user=request.user)
        .exclude(end_date__lt=today)
        .select_related("organizer__profile")
        .distinct()
        .order_by(F("start_date").asc(nulls_last=True), "destination", "pk")
    )
    memberships = {
        m.trip_id: m for m in Membership.objects.filter(user=request.user, trip__in=trips)
    }
    organized = [t.pk for t in trips if memberships[t.pk].role == Membership.Role.ORGANIZER]
    pending_counts = dict(
        ItineraryItem.objects.filter(trip__in=organized, status=ItineraryItem.Status.PROPOSED)
        .values("trip")
        .annotate(n=Count("pk"))
        .values_list("trip", "n")
    )
    for trip in trips:
        membership = memberships[trip.pk]
        trip.my_role = membership.role
        trip.my_role_label = membership.get_role_display()
        # Organizers don't RSVP to their own trips, so only show RSVPs for trips you were
        # invited to.
        if membership.role == Membership.Role.PARTICIPANT:
            trip.my_rsvp = membership.rsvp
            trip.my_rsvp_label = membership.get_rsvp_display()
        else:
            trip.my_rsvp = trip.my_rsvp_label = ""
        trip.pending_count = pending_counts.get(trip.pk, 0)
        trip.needs_response = trip.my_rsvp == Membership.Rsvp.PENDING
    return render(request, "trips/dashboard.html", {"trips": trips})


def _is_htmx(request):
    """True when htmx sent the request, so it wants a piece of the page, not a whole page."""
    return request.headers.get("HX-Request") == "true"


def _itinerary_context(request, trip):
    """What the itinerary section of the trip page needs (templates/trips/_itinerary.html)."""
    items = list(trip.itinerary_items.select_related("proposed_by__profile", "target"))
    # Change and removal proposals are shown under the item they're about, not as items.
    pending_by_target = {}
    for item in items:
        # The suggester's account may have been deleted (proposed_by is then empty).
        if item.source == ItineraryItem.Source.AI:
            item.suggested_by = "AI"
        else:
            item.suggested_by = (
                traveler_name(item.proposed_by) if item.proposed_by else "a former member"
            )
        if item.kind != ItineraryItem.Kind.ADD and item.is_proposal:
            pending_by_target.setdefault(item.target_id, []).append(item)
    days = {}
    for item in items:
        if item.kind == ItineraryItem.Kind.ADD:
            item.pending_changes = pending_by_target.get(item.pk, [])
            days.setdefault(item.date, []).append(item)
    return {
        "trip": trip,
        "is_organizer": trip.is_organizer(request.user),
        "pending_count": sum(1 for item in items if item.is_proposal),
        "days": sorted(days.items()),
    }


def _itinerary_response(request, trip):
    """After an itinerary action: htmx gets the refreshed itinerary section (with the
    action's message inside it); a normal form post is sent back to the trip page."""
    if _is_htmx(request):
        context = {**_itinerary_context(request, trip), "show_messages": True}
        return render(request, "trips/_itinerary.html", context)
    return redirect("trip_detail", pk=trip.pk)


ALREADY_HANDLED = (
    "That suggestion was already approved, rejected, or withdrawn, so nothing changed. "
    "The itinerary below is up to date."
)


@login_required
def trip_detail(request, pk):
    trip = _get_member_trip(request, pk)
    is_organizer = trip.is_organizer(request.user)
    context = {
        **_itinerary_context(request, trip),
        **_response_context(request, trip),
        "version": live.trip_version(trip),
        "poll_seconds": live.POLL_SECONDS,
    }
    if not is_organizer:
        context["suggest_form"] = _suggest_form(trip)
    if is_organizer:
        context["ai_usage"] = ai.daily_usage(request.user)
        context["ai_needs_dates"] = not (trip.start_date and trip.end_date)
        context["invitable"] = (
            friends_of(request.user)
            .exclude(trip_memberships__trip=trip)
            .select_related("profile")
            .order_by("profile__display_name", "first_name", "pk")
        )
    return render(request, "trips/detail.html", context)


def _response_context(request, trip, form=None):
    """What the trip page's response sidebar needs (templates/trips/_response_panel.html):
    the member's own answer and its form, who's going, and which days work.

    `form` is a submitted form with errors to show again; otherwise a fresh one. The form
    starts open for invitees who haven't answered yet, and whenever it has errors.
    """
    memberships = list(trip.memberships.select_related("user__profile").order_by("pk"))
    my_membership = next(m for m in memberships if m.user_id == request.user.pk)
    if form is None:
        form = RespondForm(membership=my_membership)
    pending = my_membership.rsvp == Membership.Rsvp.PENDING and not my_membership.is_organizer
    return {
        "trip": trip,
        "is_organizer": trip.is_organizer(request.user),
        "memberships": memberships,
        "my_membership": my_membership,
        "my_available_days": my_membership.availability.filter(
            date__in=trip.days(), is_available=True
        ).count(),
        "availability": _availability_by_day(trip, memberships),
        "respond_form": form,
        "response_open": pending or form.is_bound,
    }


def _response_panel_response(request, trip, form=None):
    """htmx answer for the response form: the refreshed sidebar sections, plus the invite
    banner (swapped in where it already is) so it disappears once the person has answered."""
    context = {**_response_context(request, trip, form), "show_messages": True}
    html = render_to_string("trips/_response_panel.html", context, request=request)
    html += render_to_string("trips/_invite_banner.html", {**context, "oob": True}, request=request)
    return HttpResponse(html)


@login_required
def trip_version(request, pk):
    """Polled by the trip page (#21, trips/live.py): has the trip changed since the version
    the page shows? 204 (htmx does nothing) if not; otherwise the watcher with the
    "out of date" banner. Members only."""
    trip = _get_member_trip(request, pk)
    seen = request.headers.get(live.HEADER)
    if not seen or seen == live.trip_version(trip):
        return HttpResponse(status=204)
    return HttpResponse(live.render_watch(request, trip, seen, stale=True))


@login_required
@live.tracks_version
def trip_respond(request, pk):
    """The signed-in member's own RSVP and availability (#16).

    There's no person in the URL or the form: this only ever loads and saves the
    requesting user's membership, so nobody can answer for someone else.
    """
    trip = _get_member_trip(request, pk)
    membership = get_object_or_404(Membership, trip=trip, user=request.user)
    form = RespondForm(request.POST if request.method == "POST" else None, membership=membership)
    htmx = request.method == "POST" and _is_htmx(request)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your response is saved. You can change it any time.")
        if htmx:
            return _response_panel_response(request, trip)
        return redirect("trip_detail", pk=trip.pk)
    if htmx:
        # Show the errors in the sidebar form, keeping what the person picked and typed.
        return _response_panel_response(request, trip, form)
    return render(
        request, "trips/respond.html", {"trip": trip, "form": form, "membership": membership}
    )


@login_required
def trip_create(request):
    form = TripForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            trip = form.save(commit=False)
            trip.organizer = request.user
            trip.save()
            Membership.objects.create(
                trip=trip,
                user=request.user,
                role=Membership.Role.ORGANIZER,
                rsvp=Membership.Rsvp.YES,
            )
        messages.success(request, f"Trip to {trip.destination} created. You're the organizer.")
        return redirect("trip_detail", pk=trip.pk)
    return render(
        request,
        "trips/form.html",
        _form_context(request, form, heading="Plan a new trip", submit_label="Create trip"),
    )


@login_required
def trip_edit(request, pk):
    trip = _get_member_trip(request, pk)
    if not trip.is_organizer(request.user):
        raise PermissionDenied("Only the trip's organizer can edit it.")
    form = TripForm(request.POST or None, instance=trip)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Trip details saved.")
        return redirect("trip_detail", pk=trip.pk)
    return render(
        request,
        "trips/form.html",
        _form_context(
            request,
            form,
            trip=trip,
            heading=f"Edit {trip.destination}",
            submit_label="Save changes",
        ),
    )


@login_required
def item_add(request, pk):
    trip = _get_organizer_trip(request, pk, "add itinerary items")
    form = ItineraryItemForm(request.POST or None, trip=trip)
    if request.method == "POST" and form.is_valid():
        item = form.save(commit=False)
        item.trip = trip
        # Items the organizer adds are approved straight away.
        item.status = ItineraryItem.Status.APPROVED
        item.proposed_by = request.user
        item.save()
        messages.success(request, f"Added “{item.title}” to the itinerary.")
        return redirect("trip_detail", pk=trip.pk)
    return render(
        request,
        "trips/item_form.html",
        {"form": form, "trip": trip, "heading": "Add an itinerary item", "submit_label": "Add"},
    )


@login_required
def item_edit(request, pk, item_pk):
    trip = _get_organizer_trip(request, pk, "edit itinerary items")
    item = get_object_or_404(ItineraryItem, pk=item_pk, trip=trip, kind=ItineraryItem.Kind.ADD)
    form = ItineraryItemForm(request.POST or None, instance=item, trip=trip)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Saved “{item.title}”.")
        return redirect("trip_detail", pk=trip.pk)
    return render(
        request,
        "trips/item_form.html",
        {
            "form": form,
            "trip": trip,
            "heading": f"Edit “{item.title}”",
            "submit_label": "Save changes",
        },
    )


@login_required
def item_delete(request, pk, item_pk):
    """GET shows a confirmation page; POST deletes."""
    trip = _get_organizer_trip(request, pk, "remove itinerary items")
    item = get_object_or_404(ItineraryItem, pk=item_pk, trip=trip, kind=ItineraryItem.Kind.ADD)
    if request.method == "POST":
        title = item.title
        item.delete()
        messages.success(request, f"Removed “{title}” from the itinerary.")
        return redirect("trip_detail", pk=trip.pk)
    return render(request, "trips/item_confirm_delete.html", {"trip": trip, "item": item})


def _suggest_form(trip, data=None):
    """The trip page's inline "Suggest an item" form. Its own ids (suggest_title, ...) keep
    it from clashing with other forms on the page; field names match the separate page."""
    return ItineraryItemForm(data, trip=trip, auto_id="suggest_%s")


def _suggest_form_response(request, trip, form, refresh_itinerary=False):
    """htmx answer for the inline suggestion form: the form itself (with errors, or empty with
    a confirmation), plus optionally the refreshed itinerary, swapped in alongside it."""
    context = {"trip": trip, "suggest_form": form, "suggest_open": True}
    html = render_to_string("trips/_suggest_form.html", context, request=request)
    if refresh_itinerary:
        itinerary = {**_itinerary_context(request, trip), "oob": True}
        html += render_to_string("trips/_itinerary.html", itinerary, request=request)
    return HttpResponse(html)


@login_required
@live.tracks_version
def propose_add(request, pk):
    trip = _get_participant_trip(request, pk)
    htmx = request.method == "POST" and _is_htmx(request)
    if htmx:
        form = _suggest_form(trip, request.POST)
    else:
        form = ItineraryItemForm(request.POST or None, trip=trip)
    if request.method == "POST" and form.is_valid():
        proposal = form.save(commit=False)
        proposal.trip = trip
        proposal.kind = ItineraryItem.Kind.ADD
        proposal.status = ItineraryItem.Status.PROPOSED
        proposal.proposed_by = request.user
        proposal.save()
        messages.success(
            request, f"Suggested “{proposal.title}”. The organizer will approve or reject it."
        )
        if htmx:
            # An empty form with the confirmation, ready for the next idea.
            return _suggest_form_response(
                request, trip, _suggest_form(trip), refresh_itinerary=True
            )
        return redirect("trip_detail", pk=trip.pk)
    if htmx:
        return _suggest_form_response(request, trip, form)
    return render(
        request,
        "trips/item_form.html",
        {
            "form": form,
            "trip": trip,
            "heading": "Suggest an itinerary item",
            "intro": "The organizer approves suggestions before they join the itinerary.",
            "submit_label": "Send suggestion",
        },
    )


@login_required
def propose_edit(request, pk, item_pk):
    trip = _get_participant_trip(request, pk)
    target = _get_approved_item(trip, item_pk)
    initial = {name: getattr(target, name) for name in ItineraryItem.COMPARED_FIELDS}
    form = ItineraryItemForm(request.POST or None, initial=initial, trip=trip)
    if request.method == "POST" and form.is_valid():
        proposal = form.save(commit=False)
        proposal.trip = trip
        proposal.kind = ItineraryItem.Kind.EDIT
        proposal.status = ItineraryItem.Status.PROPOSED
        proposal.target = target
        proposal.proposed_by = request.user
        if not proposal.changes():
            form.add_error(None, "You haven't changed anything yet.")
        else:
            proposal.save()
            messages.success(
                request,
                f"Suggested a change to “{target.title}”. The organizer will approve or reject it.",
            )
            return redirect("trip_detail", pk=trip.pk)
    return render(
        request,
        "trips/item_form.html",
        {
            "form": form,
            "trip": trip,
            "heading": f"Suggest a change to “{target.title}”",
            "intro": "Edit the details below. Nothing changes until the organizer approves.",
            "submit_label": "Send suggestion",
        },
    )


@login_required
def propose_remove(request, pk, item_pk):
    """GET shows a confirmation page with an optional reason; POST sends the proposal."""
    trip = _get_participant_trip(request, pk)
    target = _get_approved_item(trip, item_pk)
    # An empty reason still counts as submitting, so bind on the method, not on the data.
    form = ProposeRemovalForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        already = target.change_proposals.filter(
            kind=ItineraryItem.Kind.REMOVE,
            status=ItineraryItem.Status.PROPOSED,
            proposed_by=request.user,
        ).exists()
        if already:
            messages.info(request, f"You've already suggested removing “{target.title}”.")
        else:
            ItineraryItem.objects.create(
                trip=trip,
                kind=ItineraryItem.Kind.REMOVE,
                status=ItineraryItem.Status.PROPOSED,
                target=target,
                proposed_by=request.user,
                title=target.title,
                date=target.date,
                time=target.time,
                location=target.location,
                notes=form.cleaned_data["reason"],
            )
            messages.success(
                request,
                f"Suggested removing “{target.title}”. The organizer will approve or reject it.",
            )
        return redirect("trip_detail", pk=trip.pk)
    return render(
        request, "trips/propose_remove.html", {"trip": trip, "item": target, "form": form}
    )


def _get_pending_proposal(trip, item_pk):
    """The trip's pending suggestion, or None if it's gone or no longer pending (someone else
    approved, rejected, or withdrew it while this person's page was open).

    An item that belongs to a different trip is still a 404, as before.
    """
    if ItineraryItem.objects.filter(pk=item_pk).exclude(trip=trip).exists():
        raise Http404("Suggestion not found")
    return (
        ItineraryItem.objects.select_related("target")
        .filter(pk=item_pk, trip=trip, status=ItineraryItem.Status.PROPOSED)
        .first()
    )


def _rebase_other_changes(target, before):
    """After a change to `target` is approved, update its other pending change proposals.

    A change proposal stores a full copy of the item. Fields its author didn't touch still
    hold the old values, so approving it later would quietly undo the change just approved.
    Move those untouched fields to the new values; drop proposals left with no changes.
    """
    pending = target.change_proposals.filter(
        kind=ItineraryItem.Kind.EDIT, status=ItineraryItem.Status.PROPOSED
    )
    for other in pending:
        for name, old_value in before.items():
            if getattr(other, name) == old_value:
                setattr(other, name, getattr(target, name))
        other.target = target
        if other.changes():
            other.save()
        else:
            other.delete()


@login_required
@live.tracks_version
@require_POST
def proposal_approve(request, pk, item_pk):
    """The organizer accepts a suggestion and it takes effect."""
    trip = _get_organizer_trip(request, pk, "approve suggestions")
    proposal = _get_pending_proposal(trip, item_pk)
    if proposal is None:
        messages.warning(request, ALREADY_HANDLED)
        return _itinerary_response(request, trip)
    Kind = ItineraryItem.Kind

    if proposal.kind != Kind.REMOVE and not trip.covers(proposal.date):
        messages.error(
            request,
            f"“{proposal.title}” is on {proposal.date:%b} {proposal.date.day}, outside the "
            "trip dates. Reject it, or change the trip dates first.",
        )
        return _itinerary_response(request, trip)

    with transaction.atomic():
        if proposal.kind == Kind.ADD:
            proposal.status = ItineraryItem.Status.APPROVED
            proposal.save(update_fields=["status"])
            messages.success(request, f"Approved: added “{proposal.title}” to the itinerary.")
        elif proposal.kind == Kind.EDIT:
            target = proposal.target
            before = {name: getattr(target, name) for name in ItineraryItem.COMPARED_FIELDS}
            for name in ItineraryItem.COMPARED_FIELDS:
                setattr(target, name, getattr(proposal, name))
            target.save()
            proposal.delete()
            _rebase_other_changes(target, before)
            messages.success(request, f"Approved: updated “{target.title}”.")
        else:
            title = proposal.target.title
            # Deleting the item also deletes every proposal about it, including this one.
            proposal.target.delete()
            messages.success(request, f"Approved: removed “{title}” from the itinerary.")
    return _itinerary_response(request, trip)


@login_required
@live.tracks_version
@require_POST
def proposal_reject(request, pk, item_pk):
    """The organizer turns down a suggestion; the itinerary stays as it is."""
    trip = _get_organizer_trip(request, pk, "reject suggestions")
    proposal = _get_pending_proposal(trip, item_pk)
    if proposal is None:
        messages.warning(request, ALREADY_HANDLED)
        return _itinerary_response(request, trip)
    proposal.delete()
    messages.info(request, "Suggestion rejected. The itinerary is unchanged.")
    return _itinerary_response(request, trip)


@login_required
@live.tracks_version
@require_POST
def proposal_withdraw(request, pk, item_pk):
    """A participant takes back one of their own pending suggestions."""
    trip = _get_member_trip(request, pk)
    proposal = _get_pending_proposal(trip, item_pk)
    if proposal is None:
        messages.warning(request, ALREADY_HANDLED)
        return _itinerary_response(request, trip)
    if proposal.proposed_by_id != request.user.id:
        raise PermissionDenied("You can only withdraw your own suggestions.")
    proposal.delete()
    messages.success(request, "Suggestion withdrawn.")
    return _itinerary_response(request, trip)


@login_required
@require_POST
def trip_invite(request, pk):
    trip = _get_member_trip(request, pk)
    if not trip.is_organizer(request.user):
        raise PermissionDenied("Only the trip's organizer can invite people.")
    form = InviteForm(request.POST, organizer=request.user)
    if not form.is_valid():
        for error in form.errors.get("friends", []):
            messages.error(request, error)
        return redirect("trip_detail", pk=trip.pk)

    invited = []
    with transaction.atomic():
        for friend in form.cleaned_data["friends"]:
            _, created = Membership.objects.get_or_create(
                trip=trip,
                user=friend,
                defaults={
                    "role": Membership.Role.PARTICIPANT,
                    "rsvp": Membership.Rsvp.PENDING,
                },
            )
            if created:
                invited.append(traveler_name(friend))
    if invited:
        messages.success(request, f"Invited {', '.join(invited)}.")
    else:
        messages.info(request, "Everyone you picked is already on this trip.")
    return redirect("trip_detail", pk=trip.pk)


@login_required
@require_POST
def ai_generate(request, pk):
    """The organizer asks the AI for a draft itinerary; items arrive as proposals (#20)."""
    trip = _get_organizer_trip(request, pk, "generate an itinerary with AI")
    if not (trip.start_date and trip.end_date):
        messages.error(
            request, "Add the trip's start and end dates before generating an itinerary."
        )
        return redirect("trip_detail", pk=trip.pk)
    usage = ai.daily_usage(request.user)
    if usage.reached:
        messages.error(
            request,
            f"You've used all {usage.limit} AI itineraries for today. "
            "You can generate again after midnight (Eastern time).",
        )
        return redirect("trip_detail", pk=trip.pk)

    try:
        suggestions = ai.generate_itinerary(trip)
    except ai.AIItineraryError:
        messages.error(request, ai.FRIENDLY_ERROR)
        return redirect("trip_detail", pk=trip.pk)

    with transaction.atomic():
        ItineraryItem.objects.bulk_create(
            ItineraryItem(
                trip=trip,
                title=suggestion.title,
                date=suggestion.date,
                time=suggestion.time,
                location=suggestion.location,
                notes=suggestion.notes,
                kind=ItineraryItem.Kind.ADD,
                status=ItineraryItem.Status.PROPOSED,
                source=ItineraryItem.Source.AI,
            )
            for suggestion in suggestions
        )
        AIGeneration.objects.create(user=request.user, trip=trip, item_count=len(suggestions))
    messages.success(
        request,
        f"The AI suggested {len(suggestions)} item{'s' if len(suggestions) != 1 else ''}. "
        "Approve the ones you want; they're marked proposed below.",
    )
    return redirect("trip_detail", pk=trip.pk)
