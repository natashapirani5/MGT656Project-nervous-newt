"""#18: the trips dashboard shows my role and anything waiting on me."""

import datetime
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from trips.models import ItineraryItem, Membership, Trip


def days_from_now(n):
    return timezone.localdate() + datetime.timedelta(days=n)


def make_user(email, name):
    user = User.objects.create_user(email, email=email, password="pw-strong-123", first_name=name)
    Profile.objects.create(user=user, display_name=name)
    return user


class DashboardTests(TestCase):
    def setUp(self):
        self.me = make_user("me@example.com", "Mia")
        self.host = make_user("host@example.com", "Hana")
        self.url = reverse("dashboard")

    def trip(self, destination, start=None, length=2, organizer=None, rsvp=None):
        """A trip the test user is on: organizer unless `organizer` is someone else."""
        organizer = organizer or self.me
        trip = Trip.objects.create(
            organizer=organizer,
            destination=destination,
            start_date=days_from_now(start) if start is not None else None,
            end_date=days_from_now(start + length) if start is not None else None,
        )
        Membership.objects.create(trip=trip, user=organizer, role=Membership.Role.ORGANIZER)
        if organizer != self.me:
            Membership.objects.create(
                trip=trip,
                user=self.me,
                role=Membership.Role.PARTICIPANT,
                rsvp=rsvp or Membership.Rsvp.PENDING,
            )
        return trip

    def propose(self, trip, kind=ItineraryItem.Kind.ADD, status=ItineraryItem.Status.PROPOSED):
        return ItineraryItem.objects.create(
            trip=trip,
            title="Idea",
            date=trip.start_date or days_from_now(1),
            kind=kind,
            status=status,
        )

    def get(self):
        self.client.force_login(self.me)
        return self.client.get(self.url)

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('login')}?next={self.url}")

    def test_card_shows_my_role(self):
        mine = self.trip("Kyoto", start=5)
        invited = self.trip("Lisbon", start=6, organizer=self.host, rsvp=Membership.Rsvp.YES)
        trips = {t.pk: t for t in self.get().context["trips"]}
        self.assertEqual(trips[mine.pk].my_role_label, "Organizer")
        self.assertEqual(trips[invited.pk].my_role_label, "Participant")
        page = self.get()
        self.assertContains(page, "Organizer</span>")
        self.assertContains(page, "Participant</span>")

    def test_card_shows_my_rsvp_for_invited_trips_only(self):
        self.trip("Kyoto", start=5)
        self.trip("Lisbon", start=6, organizer=self.host, rsvp=Membership.Rsvp.MAYBE)
        page = self.get()
        self.assertContains(page, "Your RSVP: Maybe (with conditions)", count=1)
        self.assertContains(page, "Organized by you")
        self.assertContains(page, "Organized by Hana")
        self.assertNotContains(page, "host@example.com")  # names only, never emails

    def test_unanswered_invite_is_highlighted_with_respond_button(self):
        trip = self.trip("Lisbon", start=6, organizer=self.host)
        page = self.get()
        self.assertContains(page, "border-warning")
        self.assertContains(page, "Invite waiting for your reply")
        self.assertContains(
            page, f'href="{reverse("trip_respond", args=[trip.pk])}">Respond to invite</a>'
        )

    def test_answered_invite_is_not_highlighted(self):
        self.trip("Lisbon", start=6, organizer=self.host, rsvp=Membership.Rsvp.NO)
        page = self.get()
        self.assertNotContains(page, "Respond to invite")
        self.assertNotContains(page, "border-warning")
        self.assertContains(page, "Your RSVP: No")

    def test_organizer_sees_count_of_waiting_suggestions(self):
        mine = self.trip("Kyoto", start=5)
        self.propose(mine)
        self.propose(mine, kind=ItineraryItem.Kind.EDIT)
        self.propose(mine, kind=ItineraryItem.Kind.REMOVE)
        self.propose(mine, status=ItineraryItem.Status.APPROVED)  # not waiting
        other = self.trip("Oslo", start=7)
        self.propose(other)
        trips = {t.pk: t for t in self.get().context["trips"]}
        self.assertEqual(trips[mine.pk].pending_count, 3)
        self.assertEqual(trips[other.pk].pending_count, 1)
        page = self.get()
        self.assertContains(page, "3 suggestions waiting for approval")
        self.assertContains(page, "1 suggestion waiting for approval")

    def test_no_count_when_nothing_is_waiting(self):
        self.trip("Kyoto", start=5)
        self.assertNotContains(self.get(), "waiting for approval")

    def test_participants_do_not_see_the_waiting_count(self):
        invited = self.trip("Lisbon", start=6, organizer=self.host, rsvp=Membership.Rsvp.YES)
        self.propose(invited)
        trips = {t.pk: t for t in self.get().context["trips"]}
        self.assertEqual(trips[invited.pk].pending_count, 0)
        self.assertNotContains(self.get(), "waiting for approval")

    def test_soonest_first_and_dates_tbd_last(self):
        self.trip("Dates TBD trip")
        self.trip("Later", start=40)
        self.trip("Soon B", start=3)
        self.trip("Soon A", start=3)
        self.trip("In progress", start=-1)  # started yesterday, still upcoming
        self.trip("Over", start=-10)  # ended a week ago: hidden
        names = [t.destination for t in self.get().context["trips"]]
        self.assertEqual(names, ["In progress", "Soon A", "Soon B", "Later", "Dates TBD trip"])

    def test_no_trips_shows_create_first_trip_button(self):
        page = self.get()
        self.assertContains(page, "No upcoming trips yet.")
        self.assertContains(page, f'href="{reverse("trip_create")}">Create your first trip</a>')
        self.assertNotContains(page, ">New trip</a>")

    def test_with_trips_shows_new_trip_button_instead(self):
        self.trip("Kyoto", start=5)
        page = self.get()
        self.assertContains(page, ">New trip</a>")
        self.assertNotContains(page, "Create your first trip")

    def test_query_count_does_not_grow_with_trips(self):
        for n in range(3):
            self.propose(self.trip(f"Trip {n}", start=n + 1))
        self.client.force_login(self.me)
        self.client.get(self.url)  # warm up session and auth queries
        with self.assertNumQueries(5):
            self.client.get(self.url)
        for n in range(3, 8):
            self.trip(f"Invite {n}", start=n + 1, organizer=self.host)
        with self.assertNumQueries(5):
            self.client.get(self.url)


class SeededDashboardTests(TestCase):
    def setUp(self):
        call_command("seed", stdout=StringIO())
        call_command("seed", stdout=StringIO())

    def test_grader_participant_sees_pending_invite_and_montreal(self):
        self.client.force_login(User.objects.get(username="member@example.com"))
        page = self.client.get(reverse("dashboard"))
        names = [t.destination for t in page.context["trips"]]
        self.assertEqual(names, ["Montreal, Canada", "Lisbon, Portugal"])
        self.assertContains(page, "Respond to invite", count=1)
        self.assertContains(page, "Your RSVP: Maybe (with conditions)")

    def test_grader_organizer_sees_waiting_suggestions(self):
        self.client.force_login(User.objects.get(username="admin@example.com"))
        page = self.client.get(reverse("dashboard"))
        self.assertContains(page, "3 suggestions waiting for approval")
        self.assertContains(page, "Organizer</span>")
        self.assertNotContains(page, "Lisbon")

    def test_reseeding_keeps_a_graders_reply(self):
        lisbon = Membership.objects.get(
            trip__destination="Lisbon, Portugal", user__username="member@example.com"
        )
        lisbon.rsvp = Membership.Rsvp.YES
        lisbon.save()
        call_command("seed", stdout=StringIO())
        lisbon.refresh_from_db()
        self.assertEqual(lisbon.rsvp, Membership.Rsvp.YES)
