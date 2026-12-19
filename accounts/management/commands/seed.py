"""Idempotent demo data + grader accounts. Safe to run any number of times.

Accounts (fake data, passwords used nowhere else):
  organizer: admin@example.com
  participant: member@example.com
Passwords come from SEED_ORGANIZER_PASSWORD / SEED_PARTICIPANT_PASSWORD. Never commit real
ones: set them in the Render dashboard per environment. If one is unset, the local-only
password below is used when DEBUG is on; otherwise that account is locked (unusable
password), so a deployed site never accepts a password that is in this public repo.
"""

import datetime
import os

from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import Profile
from friends.models import Friendship
from trips.models import Availability, ItineraryItem, Membership, Trip

ORGANIZER_EMAIL = "admin@example.com"
PARTICIPANT_EMAIL = "member@example.com"
# Local development only (DEBUG on). Never accepted on staging or production.
LOCAL_DEV_PASSWORD = "local-dev-only-password"
SEED_TRIP_DESTINATION = "Montreal, Canada"
# A second trip, organized by a demo traveler, where the grader participant hasn't replied
# yet, so the dashboard (#18) shows a "Respond to invite" card right away.
INVITE_TRIP_DESTINATION = "Lisbon, Portugal"

# Demo travelers (no usable password; they exist so graders can search and get requests).
# Demo travelers have full travel profiles so graders can open them (#19).
DEMO_TRAVELERS = [
    {
        "email": "sam.rivera@example.com",
        "name": "Sam Rivera",
        "home_city": "Chicago, IL",
        "interests": "street food, cycling",
        "wishlist_destinations": "Mexico City, Hanoi",
        "trip_preferences": "early riser, happy in hostels",
    },
    {
        "email": "priya.shah@example.com",
        "name": "Priya Shah",
        "home_city": "Austin, TX",
        "interests": "live music, hot springs",
        "wishlist_destinations": "Reykjavik, Nashville",
        "trip_preferences": "likes a packed schedule, prefers Airbnbs",
    },
    {
        "email": "jordan.lee@example.com",
        "name": "Jordan Lee",
        "home_city": "Seattle, WA",
        "interests": "hiking, coffee",
        "wishlist_destinations": "Banff, Kyoto, Montreal",
        "trip_preferences": "budget-friendly, travels carry-on only",
    },
]


def upsert_first(model, lookup, values):
    """Update the oldest row matching `lookup` with `values`, or create one.

    Unlike update_or_create, this never fails when graders have since made more rows that
    match (e.g. the organizer added a second item with a seeded title). The seed runs on
    every deploy, so it must not crash on real data.
    """
    row = model.objects.filter(**lookup).order_by("pk").first()
    if row is None:
        return model.objects.create(**lookup, **values)
    for name, value in values.items():
        setattr(row, name, value)
    row.save()
    return row


def create_if_missing(model, lookup, values):
    """Create a row unless one matching `lookup` exists. Never fails on duplicates."""
    row = model.objects.filter(**lookup).order_by("pk").first()
    return row or model.objects.create(**lookup, **values)


def seed_password(env_var):
    """The password for a grader account, or None to lock it (see the module docstring)."""
    password = os.environ.get(env_var, "").strip()
    if password:
        return password
    return LOCAL_DEV_PASSWORD if settings.DEBUG else None


def upsert_user(email, password, name, profile_fields, is_staff=False):
    user, _ = User.objects.get_or_create(username=email, defaults={"email": email})
    user.email = email
    user.first_name = name
    user.is_staff = is_staff
    user.is_superuser = is_staff
    if password:
        user.set_password(password)
    else:
        user.set_unusable_password()
    user.save()
    Profile.objects.update_or_create(user=user, defaults={"display_name": name, **profile_fields})
    return user


class Command(BaseCommand):
    help = "Create demo data and grader accounts (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        organizer = upsert_user(
            ORGANIZER_EMAIL,
            seed_password("SEED_ORGANIZER_PASSWORD"),
            "Olive Organizer",
            {
                "home_city": "New Haven, CT",
                "interests": "food tours, vintage shopping, hiking",
                "wishlist_destinations": "Montreal, Lisbon, Kyoto",
                "trip_preferences": "splurges on food, prefers boutique hotels",
            },
            is_staff=True,
        )
        participant = upsert_user(
            PARTICIPANT_EMAIL,
            seed_password("SEED_PARTICIPANT_PASSWORD"),
            "Max Member",
            {
                "home_city": "Boston, MA",
                "interests": "museums, live music, scuba diving",
                "wishlist_destinations": "Montreal, Mexico City",
                "trip_preferences": "budget-conscious, prefers hostels",
            },
        )

        start = timezone.localdate() + datetime.timedelta(days=30)
        # The organizer can create trips (#15), so there may be another "Montreal, Canada".
        trip = upsert_first(
            Trip,
            lookup={"organizer": organizer, "destination": SEED_TRIP_DESTINATION},
            values={
                "description": "A relaxing long weekend with great food and vintage shopping.",
                "start_date": start,
                "end_date": start + datetime.timedelta(days=3),
                "budget": 1200,
            },
        )
        organizer_membership, _ = Membership.objects.update_or_create(
            trip=trip,
            user=organizer,
            defaults={"role": Membership.Role.ORGANIZER, "rsvp": Membership.Rsvp.YES},
        )
        participant_membership, _ = Membership.objects.update_or_create(
            trip=trip,
            user=participant,
            defaults={
                "role": Membership.Role.PARTICIPANT,
                "rsvp": Membership.Rsvp.MAYBE,
                "rsvp_condition": "If we stay under $300/night",
            },
        )

        items = [
            (0, datetime.time(15, 0), "Check in & walk Old Montreal", "Old Montreal"),
            (0, datetime.time(19, 30), "Dinner at a bistro", "Plateau Mont-Royal"),
            (1, datetime.time(9, 0), "Jean-Talon Market breakfast", "Jean-Talon Market"),
            (
                1,
                datetime.time(13, 0),
                "Vintage shopping on Saint-Laurent",
                "Boulevard Saint-Laurent",
            ),
            (2, datetime.time(10, 0), "Hike up Mount Royal", "Mount Royal Park"),
        ]
        seeded = {}
        for offset, time, title, location in items:
            seeded[title] = upsert_first(
                ItineraryItem,
                lookup={
                    "trip": trip,
                    "title": title,
                    "kind": ItineraryItem.Kind.ADD,
                    "proposed_by": organizer,
                },
                values={
                    "date": start + datetime.timedelta(days=offset),
                    "time": time,
                    "location": location,
                    "status": ItineraryItem.Status.APPROVED,
                },
            )

        self.seed_proposals(
            trip,
            participant,
            start,
            seeded["Dinner at a bistro"],
            seeded["Vintage shopping on Saint-Laurent"],
        )
        self.seed_availability(trip, organizer_membership, participant_membership)
        self.seed_friends(organizer, participant)
        self.seed_pending_invite(participant)
        self.stdout.write(self.style.SUCCESS("Seed data is in place."))

    def seed_proposals(self, trip, participant, start, dinner, shopping):
        """Pending suggestions from the grader participant (#27): one of each kind, for the
        organizer to approve or reject (#28).

        Looked up without their status, so re-seeding never undoes an organizer's decision
        on them (except a rejected one, which comes back so the feature can be tried again).
        Graders may add their own matching suggestions, so these never fail on duplicates.
        """
        create_if_missing(
            ItineraryItem,
            lookup={
                "trip": trip,
                "kind": ItineraryItem.Kind.ADD,
                "proposed_by": participant,
                "title": "Late-night poutine at La Banquise",
            },
            values={
                "date": start + datetime.timedelta(days=1),
                "time": datetime.time(22, 0),
                "location": "Plateau Mont-Royal",
                "status": ItineraryItem.Status.PROPOSED,
            },
        )
        create_if_missing(
            ItineraryItem,
            lookup={
                "trip": trip,
                "kind": ItineraryItem.Kind.EDIT,
                "target": dinner,
                "proposed_by": participant,
            },
            values={
                "title": dinner.title,
                "date": dinner.date,
                "time": datetime.time(20, 30),
                "location": dinner.location,
                "notes": dinner.notes,
                "status": ItineraryItem.Status.PROPOSED,
            },
        )
        create_if_missing(
            ItineraryItem,
            lookup={
                "trip": trip,
                "kind": ItineraryItem.Kind.REMOVE,
                "target": shopping,
                "proposed_by": participant,
            },
            values={
                "title": shopping.title,
                "date": shopping.date,
                "time": shopping.time,
                "location": shopping.location,
                "notes": "I'd rather spend that afternoon at the Botanical Garden.",
                "status": ItineraryItem.Status.PROPOSED,
            },
        )

    def seed_availability(self, trip, organizer_membership, participant_membership):
        """Which days the two grader accounts can make on the seeded trip (#16).

        The organizer can make every day; the participant can't make the last one, so the
        per-day counts on the trip page differ. The trip's dates move with each run (they're
        relative to today), so answers for days no longer on the trip are cleared. Days a
        grader has already answered are left alone, so re-seeding never undoes their changes.
        """
        days = trip.days()
        days_they_cant_make = [
            (organizer_membership, set()),
            (participant_membership, {days[-1]}),
        ]
        for membership, cant_make in days_they_cant_make:
            membership.availability.exclude(date__in=days).delete()
            for day in days:
                Availability.objects.get_or_create(
                    membership=membership,
                    date=day,
                    defaults={"is_available": day not in cant_make},
                )

    def seed_friends(self, organizer, participant):
        demo = {}
        for traveler in DEMO_TRAVELERS:
            email, name = traveler["email"], traveler["name"]
            user, created = User.objects.get_or_create(
                username=email, defaults={"email": email, "first_name": name}
            )
            if created:
                user.set_unusable_password()
                user.save()
            profile_fields = {k: v for k, v in traveler.items() if k not in ("email", "name")}
            Profile.objects.update_or_create(
                user=user, defaults={"display_name": name, **profile_fields}
            )
            demo[email] = user

        # The two grader accounts are always friends.
        row = Friendship.between(organizer, participant)
        if row is None:
            row = Friendship(from_user=organizer, to_user=participant)
        if row.status != Friendship.Status.ACCEPTED:
            row.status = Friendship.Status.ACCEPTED
            row.accepted_at = timezone.now()
            row.save()

        # Pending requests graders can accept or decline. Only created when the pair has
        # no relationship yet, so re-seeding never undoes what a grader did (except a
        # declined request, which comes back so the feature can be tried again).
        for sender_email, recipient in [
            ("sam.rivera@example.com", organizer),
            ("priya.shah@example.com", participant),
        ]:
            sender = demo[sender_email]
            if Friendship.between(sender, recipient) is None:
                Friendship.objects.create(from_user=sender, to_user=recipient)

        # A friend of the organizer who isn't on the seeded trip yet, so graders can try
        # trip invites (#15) right away. Like above, only created if the pair has no row.
        jordan = demo["jordan.lee@example.com"]
        if Friendship.between(organizer, jordan) is None:
            Friendship.objects.create(
                from_user=organizer,
                to_user=jordan,
                status=Friendship.Status.ACCEPTED,
                accepted_at=timezone.now(),
            )

    def seed_pending_invite(self, participant):
        host = User.objects.get(username="jordan.lee@example.com")
        start = timezone.localdate() + datetime.timedelta(days=60)
        trip = upsert_first(
            Trip,
            lookup={"organizer": host, "destination": INVITE_TRIP_DESTINATION},
            values={
                "description": "Pastéis, trams, and fado. Join if you can!",
                "start_date": start,
                "end_date": start + datetime.timedelta(days=4),
                "budget": 1500,
            },
        )
        Membership.objects.update_or_create(
            trip=trip,
            user=host,
            defaults={"role": Membership.Role.ORGANIZER, "rsvp": Membership.Rsvp.YES},
        )
        # get_or_create, so re-seeding never undoes a grader's reply to the invite.
        Membership.objects.get_or_create(
            trip=trip,
            user=participant,
            defaults={"role": Membership.Role.PARTICIPANT, "rsvp": Membership.Rsvp.PENDING},
        )
