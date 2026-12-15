"""Respond to an invite: availability and RSVP (#16)."""

import datetime
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from trips.models import Availability, Membership, Trip


def make_user(email, name):
    user = User.objects.create_user(email, email=email, password="pw-strong-123", first_name=name)
    Profile.objects.create(user=user, display_name=name)
    return user


def day_field(day):
    return f"day_{day.isoformat()}"


class RespondTestCase(TestCase):
    def setUp(self):
        self.organizer = make_user("org@example.com", "Olive")
        self.invitee = make_user("inv@example.com", "Ivy")
        self.other = make_user("oth@example.com", "Oscar")
        self.outsider = make_user("out@example.com", "Otto")

        self.start = timezone.localdate() + datetime.timedelta(days=10)
        self.trip = Trip.objects.create(
            organizer=self.organizer,
            destination="Lisbon",
            description="Pastéis de nata and tram rides.",
            start_date=self.start,
            end_date=self.start + datetime.timedelta(days=2),
        )
        self.days = self.trip.days()
        self.org_m = Membership.objects.create(
            trip=self.trip,
            user=self.organizer,
            role=Membership.Role.ORGANIZER,
            rsvp=Membership.Rsvp.YES,
        )
        self.inv_m = Membership.objects.create(trip=self.trip, user=self.invitee)
        self.other_m = Membership.objects.create(trip=self.trip, user=self.other)

        self.url = reverse("trip_respond", args=[self.trip.pk])
        self.detail = reverse("trip_detail", args=[self.trip.pk])

    def respond(self, rsvp="yes", condition="", days=None, **extra):
        data = {"rsvp": rsvp, "rsvp_condition": condition, **extra}
        for day, answer in (days or {}).items():
            data[day_field(day)] = answer
        return self.client.post(self.url, data)

    def answers(self, membership):
        return dict(membership.availability.values_list("date", "is_available"))


class TripDaysTests(TestCase):
    def test_days_cover_start_to_end_inclusive(self):
        start = datetime.date(2027, 3, 30)
        trip = Trip(start_date=start, end_date=datetime.date(2027, 4, 2))
        self.assertEqual(
            trip.days(),
            [start + datetime.timedelta(days=n) for n in range(4)],
        )

    def test_no_days_until_both_dates_are_set(self):
        self.assertEqual(Trip().days(), [])
        self.assertEqual(Trip(start_date=datetime.date(2027, 1, 1)).days(), [])


class InviteOverviewTests(RespondTestCase):
    def test_invitee_sees_trip_overview_and_who_else_is_invited(self):
        self.client.force_login(self.invitee)
        response = self.client.get(self.detail)
        self.assertContains(response, "Lisbon")
        self.assertContains(response, "Pastéis de nata and tram rides.")
        self.assertContains(response, self.start.strftime("%b"))
        self.assertContains(response, "Organized by Olive")
        self.assertContains(response, "Oscar")  # the other invitee
        self.assertContains(response, "Olive invited you.")
        # #21: the response form is on the trip page, open, and the banner jumps to it.
        self.assertContains(response, f'action="{self.url}"')
        self.assertContains(response, 'href="#your-response"')

    def test_invitee_finds_trip_from_trips_page_with_respond_prompt(self):
        self.client.force_login(self.invitee)
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "Lisbon")
        self.assertContains(response, "Invite waiting for your reply")
        self.assertContains(response, f'href="{self.url}"')

    def test_trips_page_shows_rsvp_after_responding(self):
        self.client.force_login(self.invitee)
        self.respond("no")
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "Your RSVP: No")
        self.assertNotContains(response, "Invite waiting for your reply")

    def test_no_invite_prompt_once_answered_or_for_organizer(self):
        self.client.force_login(self.invitee)
        self.respond("yes")
        self.assertNotContains(self.client.get(self.detail), "invited you.")
        self.client.force_login(self.organizer)
        self.assertNotContains(self.client.get(self.detail), "invited you.")
        self.assertNotContains(
            self.client.get(reverse("dashboard")), "Invite waiting for your reply"
        )


class RespondPermissionTests(RespondTestCase):
    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('login')}?next={self.url}")
        response = self.respond("yes")
        self.assertRedirects(response, f"{reverse('login')}?next={self.url}")
        self.inv_m.refresh_from_db()
        self.assertEqual(self.inv_m.rsvp, Membership.Rsvp.PENDING)

    def test_non_member_gets_not_found_and_changes_nothing(self):
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        response = self.respond("yes", days={self.days[0]: "yes"})
        self.assertEqual(response.status_code, 404)
        self.assertFalse(Membership.objects.filter(user=self.outsider).exists())
        self.assertFalse(Availability.objects.exists())

    def test_unknown_trip_is_not_found(self):
        self.client.force_login(self.invitee)
        self.assertEqual(self.client.get(reverse("trip_respond", args=[9999])).status_code, 404)

    def test_can_only_change_own_answer(self):
        """Smuggling someone else's id into the form changes only your own answer."""
        self.client.force_login(self.invitee)
        self.respond(
            "no",
            days={self.days[0]: "no"},
            user=self.other.pk,
            membership=self.other_m.pk,
            membership_id=self.other_m.pk,
        )
        self.inv_m.refresh_from_db()
        self.other_m.refresh_from_db()
        self.assertEqual(self.inv_m.rsvp, Membership.Rsvp.NO)
        self.assertEqual(self.answers(self.inv_m), {self.days[0]: False})
        self.assertEqual(self.other_m.rsvp, Membership.Rsvp.PENDING)
        self.assertEqual(self.answers(self.other_m), {})

    def test_other_members_answers_are_untouched(self):
        Availability.objects.create(membership=self.other_m, date=self.days[0], is_available=True)
        self.client.force_login(self.invitee)
        self.respond("yes", days={day: "no" for day in self.days})
        self.assertEqual(self.answers(self.other_m), {self.days[0]: True})


class RsvpTests(RespondTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.invitee)

    def test_respond_page_offers_yes_no_maybe_and_each_trip_day(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        form = response.context["form"]
        self.assertTrue(form.asks_rsvp)
        self.assertEqual(form.days, self.days)
        for value in ("yes", "no", "maybe"):
            self.assertContains(response, f'id="rsvp-{value}"')
        for day in self.days:
            self.assertContains(response, f'name="{day_field(day)}"', count=2)

    def test_rsvp_yes(self):
        response = self.respond("yes")
        self.assertRedirects(response, self.detail, fetch_redirect_response=False)
        self.inv_m.refresh_from_db()
        self.assertEqual(self.inv_m.rsvp, Membership.Rsvp.YES)
        self.assertContains(self.client.get(self.detail), "Your response is saved.")

    def test_rsvp_no(self):
        self.respond("no")
        self.inv_m.refresh_from_db()
        self.assertEqual(self.inv_m.rsvp, Membership.Rsvp.NO)

    def test_maybe_needs_a_condition(self):
        for blank in ("", "   "):
            response = self.respond("maybe", blank)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Say what your Maybe depends on")
        self.inv_m.refresh_from_db()
        self.assertEqual(self.inv_m.rsvp, Membership.Rsvp.PENDING)

    def test_maybe_with_condition_is_saved_and_shown(self):
        self.respond("maybe", "  only if it's under $800  ")
        self.inv_m.refresh_from_db()
        self.assertEqual(self.inv_m.rsvp, Membership.Rsvp.MAYBE)
        self.assertEqual(self.inv_m.rsvp_condition, "only if it's under $800")
        self.client.force_login(self.organizer)
        self.assertContains(self.client.get(self.detail), "only if it&#x27;s under $800")

    def test_condition_is_cleared_when_no_longer_maybe(self):
        self.respond("maybe", "if I get the week off")
        self.respond("yes", "if I get the week off")
        self.inv_m.refresh_from_db()
        self.assertEqual(self.inv_m.rsvp, Membership.Rsvp.YES)
        self.assertEqual(self.inv_m.rsvp_condition, "")

    def test_condition_too_long_is_rejected(self):
        response = self.respond("maybe", "x" * 301)
        self.assertEqual(response.status_code, 200)
        self.inv_m.refresh_from_db()
        self.assertEqual(self.inv_m.rsvp, Membership.Rsvp.PENDING)

    def test_rsvp_is_required_and_must_be_a_real_choice(self):
        for bad in ("", "pending", "definitely"):
            response = self.respond(bad)
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Pick Yes, No, or Maybe.")
        self.inv_m.refresh_from_db()
        self.assertEqual(self.inv_m.rsvp, Membership.Rsvp.PENDING)

    def test_can_change_rsvp_later(self):
        self.respond("maybe", "if flights are cheap")
        self.respond("no")
        self.respond("yes")
        self.inv_m.refresh_from_db()
        self.assertEqual(self.inv_m.rsvp, Membership.Rsvp.YES)
        # The page comes back filled in with the saved answer.
        self.assertEqual(self.client.get(self.url).context["form"]["rsvp"].value(), "yes")

    def test_rsvp_only_with_no_availability_is_fine(self):
        self.respond("yes")
        self.assertEqual(self.answers(self.inv_m), {})


class AvailabilityTests(RespondTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.invitee)

    def test_mark_each_day_available_or_not(self):
        d1, d2, d3 = self.days
        self.respond("yes", days={d1: "yes", d2: "no", d3: "yes"})
        self.assertEqual(self.answers(self.inv_m), {d1: True, d2: False, d3: True})

    def test_days_can_be_left_unanswered(self):
        d1, _, _ = self.days
        self.respond("yes", days={d1: "yes"})
        self.assertEqual(self.answers(self.inv_m), {d1: True})

    def test_can_change_availability_later_without_duplicates(self):
        d1, d2, d3 = self.days
        self.respond("yes", days={d1: "yes", d2: "yes", d3: "yes"})
        self.respond("yes", days={d1: "no", d2: "yes", d3: "no"})
        self.assertEqual(self.answers(self.inv_m), {d1: False, d2: True, d3: False})
        self.assertEqual(self.inv_m.availability.count(), 3)
        form = self.client.get(self.url).context["form"]
        self.assertEqual(form[day_field(d1)].value(), "no")
        self.assertEqual(form[day_field(d2)].value(), "yes")

    def test_bad_day_value_is_rejected_and_nothing_saved(self):
        response = self.respond("yes", days={self.days[0]: "perhaps"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pick Available or Not available.")
        self.assertEqual(self.answers(self.inv_m), {})
        self.inv_m.refresh_from_db()
        self.assertEqual(self.inv_m.rsvp, Membership.Rsvp.PENDING)

    def test_days_outside_the_trip_are_ignored(self):
        before = self.start - datetime.timedelta(days=1)
        self.respond("yes", days={before: "yes", self.days[0]: "yes"})
        self.assertEqual(self.answers(self.inv_m), {self.days[0]: True})

    def test_answers_for_days_dropped_from_the_trip_are_cleared(self):
        d1, d2, d3 = self.days
        self.respond("yes", days={d1: "yes", d2: "yes", d3: "yes"})
        # The organizer shortens the trip to one day.
        Trip.objects.filter(pk=self.trip.pk).update(end_date=d1)
        self.client.force_login(self.organizer)
        summary = self.client.get(self.detail).context["availability"]
        self.assertEqual([d["date"] for d in summary], [d1])
        self.client.force_login(self.invitee)
        self.respond("yes", days={d1: "no"})
        self.assertEqual(self.answers(self.inv_m), {d1: False})

    def test_trip_without_dates_still_takes_an_rsvp(self):
        Trip.objects.filter(pk=self.trip.pk).update(start_date=None, end_date=None)
        response = self.client.get(self.url)
        self.assertContains(response, "hasn't set the trip dates yet")
        self.respond("maybe", "if it's in spring")
        self.inv_m.refresh_from_db()
        self.assertEqual(self.inv_m.rsvp, Membership.Rsvp.MAYBE)
        self.assertEqual(self.answers(self.inv_m), {})

    def test_organizer_marks_availability_but_keeps_their_rsvp(self):
        self.client.force_login(self.organizer)
        response = self.client.get(self.url)
        self.assertFalse(response.context["form"].asks_rsvp)
        self.assertNotContains(response, 'id="rsvp-no"')
        self.respond("no", "never mind", days={self.days[0]: "no"})
        self.org_m.refresh_from_db()
        self.assertEqual(self.org_m.rsvp, Membership.Rsvp.YES)
        self.assertEqual(self.org_m.rsvp_condition, "")
        self.assertEqual(self.answers(self.org_m), {self.days[0]: False})


class AvailabilityCountTests(RespondTestCase):
    def test_trip_page_shows_how_many_can_make_each_day(self):
        d1, d2, d3 = self.days
        for membership, answers in [
            (self.org_m, {d1: True, d2: True, d3: False}),
            (self.inv_m, {d1: True, d2: False}),
            (self.other_m, {d1: True, d2: True}),
        ]:
            for day, ok in answers.items():
                Availability.objects.create(membership=membership, date=day, is_available=ok)

        for user in (self.organizer, self.invitee):
            self.client.force_login(user)
            response = self.client.get(self.detail)
            summary = {d["date"]: d for d in response.context["availability"]}
            self.assertEqual(summary[d1]["available_count"], 3)
            self.assertEqual(summary[d2]["available_count"], 2)
            self.assertEqual(summary[d3]["available_count"], 0)
            self.assertEqual(summary[d3]["unavailable"], ["Olive"])
            self.assertEqual(summary[d3]["unanswered_count"], 2)
            self.assertTrue(summary[d1]["is_best"])
            self.assertFalse(summary[d2]["is_best"])
            self.assertContains(response, "3 of 3 available")
            self.assertContains(response, "2 of 3 available")
            self.assertContains(response, "0 of 3 available")

    def test_counts_start_at_zero(self):
        self.client.force_login(self.invitee)
        response = self.client.get(self.detail)
        self.assertContains(response, '<span class="small">0 of 3 available</span>', count=3)
        self.assertNotContains(response, "most available")

    def test_counts_update_after_responding(self):
        self.client.force_login(self.invitee)
        self.respond("yes", days={self.days[0]: "yes"})
        response = self.client.get(self.detail)
        self.assertContains(response, "1 of 3 available")
        self.assertContains(response, "You're available 1 of 3 days.")


class SeedAvailabilityTests(TestCase):
    def test_seed_gives_grader_participant_availability_without_duplicates(self):
        call_command("seed", stdout=StringIO())
        call_command("seed", stdout=StringIO())
        member = User.objects.get(username="member@example.com")
        membership = Membership.objects.get(user=member, trip__destination="Montreal, Canada")
        trip = membership.trip
        days = trip.days()
        self.assertEqual(membership.rsvp, Membership.Rsvp.MAYBE)
        self.assertTrue(membership.rsvp_condition)
        self.assertEqual(membership.availability.count(), len(days))
        self.assertEqual(Availability.objects.filter(membership__trip=trip).count(), 2 * len(days))
        self.assertFalse(membership.availability.get(date=days[-1]).is_available)

        self.client.force_login(member)
        response = self.client.get(reverse("trip_detail", args=[trip.pk]))
        self.assertContains(response, "2 of 2 available")
        self.assertContains(response, "1 of 2 available")

    def test_reseeding_keeps_a_graders_changes(self):
        call_command("seed", stdout=StringIO())
        member = User.objects.get(username="member@example.com")
        membership = Membership.objects.get(user=member, trip__destination="Montreal, Canada")
        first = membership.trip.days()[0]
        membership.availability.filter(date=first).update(is_available=False)
        call_command("seed", stdout=StringIO())
        self.assertFalse(membership.availability.get(date=first).is_available)
