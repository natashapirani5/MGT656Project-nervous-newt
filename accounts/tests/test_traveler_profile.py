"""View a friend's travel profile (#19)."""

import re
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import Profile
from friends.models import Friendship
from trips.models import Membership, Trip


def make_user(email, name, **profile):
    user = User.objects.create_user(email, email=email, password="pw-strong-123", first_name=name)
    Profile.objects.create(user=user, display_name=name, **profile)
    return user


def befriend(a, b, status=Friendship.Status.ACCEPTED):
    return Friendship.objects.create(from_user=a, to_user=b, status=status)


def visible_text(response):
    """Page text without tags, so values echoed in attributes don't count."""
    return re.sub(r"<[^>]+>", " ", response.content.decode())


class TravelerProfileTestCase(TestCase):
    def setUp(self):
        self.alice = make_user(
            "alice@example.com",
            "Alice Adams",
            home_city="New Haven, CT",
            interests="food tours, hiking",
            wishlist_destinations="Lisbon, Kyoto",
            trip_preferences="splurges on food",
        )
        self.bob = make_user(
            "bob@example.com",
            "Bob Brown",
            home_city="Boston, MA",
            interests="scuba diving",
            wishlist_destinations="Mexico City",
            trip_preferences="prefers hostels",
        )
        self.carol = make_user("carol@example.com", "Carol Chen", home_city="Denver, CO")
        self.dave = make_user("dave@example.com", "Dave Diaz", home_city="Miami, FL")

    def url(self, user):
        return reverse("traveler_profile", args=[user.pk])

    def make_trip(self, organizer, *participants, destination="Lisbon"):
        trip = Trip.objects.create(organizer=organizer, destination=destination)
        Membership.objects.create(trip=trip, user=organizer, role=Membership.Role.ORGANIZER)
        for p in participants:
            Membership.objects.create(trip=trip, user=p)
        return trip


class WhoCanViewTests(TravelerProfileTestCase):
    def test_requires_login(self):
        url = self.url(self.bob)
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_friend_can_view_in_either_direction(self):
        befriend(self.alice, self.bob)
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get(self.url(self.bob)).status_code, 200)
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(self.url(self.alice)).status_code, 200)

    def test_person_on_a_shared_trip_can_view_without_being_friends(self):
        self.make_trip(self.alice, self.carol)
        self.client.force_login(self.carol)
        self.assertEqual(self.client.get(self.url(self.alice)).status_code, 200)
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get(self.url(self.carol)).status_code, 200)

    def test_two_participants_on_the_same_trip_can_view_each_other(self):
        self.make_trip(self.alice, self.bob, self.carol)
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(self.url(self.carol)).status_code, 200)

    def test_invitee_who_has_not_responded_still_counts_as_on_the_trip(self):
        trip = self.make_trip(self.alice)
        Membership.objects.create(trip=trip, user=self.dave, rsvp=Membership.Rsvp.PENDING)
        self.client.force_login(self.dave)
        self.assertEqual(self.client.get(self.url(self.alice)).status_code, 200)

    def test_stranger_gets_error_page(self):
        self.client.force_login(self.dave)
        response = self.client.get(self.url(self.alice))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "your friends and people on a trip with you", status_code=403)
        self.assertNotContains(response, "food tours", status_code=403)

    def test_pending_friend_request_is_not_enough(self):
        befriend(self.alice, self.dave, status=Friendship.Status.PENDING)
        for viewer, other in [(self.alice, self.dave), (self.dave, self.alice)]:
            self.client.force_login(viewer)
            self.assertEqual(self.client.get(self.url(other)).status_code, 403)

    def test_friend_of_a_friend_is_not_enough(self):
        befriend(self.alice, self.bob)
        befriend(self.bob, self.carol)
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get(self.url(self.carol)).status_code, 403)

    def test_being_on_different_trips_is_not_enough(self):
        self.make_trip(self.alice, destination="Lisbon")
        self.make_trip(self.dave, destination="Kyoto")
        self.client.force_login(self.dave)
        self.assertEqual(self.client.get(self.url(self.alice)).status_code, 403)

    def test_access_ends_after_unfriending(self):
        row = befriend(self.alice, self.bob)
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get(self.url(self.bob)).status_code, 200)
        row.delete()
        self.assertEqual(self.client.get(self.url(self.bob)).status_code, 403)

    def test_missing_user_gets_the_same_error_as_a_stranger(self):
        """So the page can't be used to find out which ids have accounts."""
        self.client.force_login(self.dave)
        response = self.client.get(reverse("traveler_profile", args=[99999]))
        self.assertEqual(response.status_code, 403)

    def test_own_id_redirects_to_editable_profile(self):
        self.client.force_login(self.alice)
        self.assertRedirects(self.client.get(self.url(self.alice)), reverse("profile"))

    def test_page_is_read_only(self):
        befriend(self.alice, self.bob)
        self.client.force_login(self.alice)
        response = self.client.post(self.url(self.bob), {"home_city": "Hacked"})
        self.assertEqual(response.status_code, 200)
        self.bob.profile.refresh_from_db()
        self.assertEqual(self.bob.profile.home_city, "Boston, MA")
        self.assertNotContains(self.client.get(self.url(self.bob)), '<form method="post">')


class ProfileContentTests(TravelerProfileTestCase):
    def test_shows_all_profile_fields(self):
        befriend(self.alice, self.bob)
        self.client.force_login(self.alice)
        response = self.client.get(self.url(self.bob))
        for text in ["Bob Brown", "Boston, MA", "scuba diving", "Mexico City", "prefers hostels"]:
            self.assertContains(response, text)
        self.assertContains(response, "Friends")

    def test_never_shows_email(self):
        befriend(self.alice, self.bob)
        self.make_trip(self.alice, self.bob)
        self.client.force_login(self.alice)
        text = visible_text(self.client.get(self.url(self.bob)))
        self.assertNotIn("bob@example.com", text)
        self.assertNotIn("@", text)

    def test_name_falls_back_without_using_email(self):
        no_name = User.objects.create_user("eve@example.com", email="eve@example.com", password="x")
        befriend(self.alice, no_name)
        self.client.force_login(self.alice)
        response = self.client.get(self.url(no_name))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("eve@example.com", visible_text(response))
        self.assertContains(response, "Traveler")
        self.assertContains(response, "Not shared yet")

    def test_lists_only_trips_both_are_on(self):
        shared = self.make_trip(self.alice, self.carol, destination="Lisbon")
        self.make_trip(self.alice, self.bob, destination="Reykjavik")
        self.client.force_login(self.carol)
        response = self.client.get(self.url(self.alice))
        self.assertContains(response, "On a trip with you")
        self.assertContains(response, reverse("trip_detail", args=[shared.pk]))
        self.assertNotContains(response, "Reykjavik")
        self.assertNotContains(response, "Friends</span>")

    def test_profile_fields_are_escaped(self):
        self.bob.profile.interests = "<script>alert(1)</script>"
        self.bob.profile.save()
        befriend(self.alice, self.bob)
        self.client.force_login(self.alice)
        response = self.client.get(self.url(self.bob))
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;")


class LinksTests(TravelerProfileTestCase):
    def test_friends_list_links_to_profiles(self):
        befriend(self.alice, self.bob)
        self.client.force_login(self.alice)
        response = self.client.get(reverse("friends"))
        self.assertContains(response, f'href="{self.url(self.bob)}"')

    def test_search_links_only_existing_friends(self):
        befriend(self.alice, self.bob)
        self.client.force_login(self.alice)
        response = self.client.get(reverse("friends"), {"q": "B"})
        self.assertContains(response, f'href="{self.url(self.bob)}"')
        response = self.client.get(reverse("friends"), {"q": "Dave"})
        self.assertContains(response, "Dave Diaz")
        self.assertNotContains(response, f'href="{self.url(self.dave)}"')

    def test_trip_page_links_other_members_not_yourself(self):
        trip = self.make_trip(self.alice, self.carol)
        self.client.force_login(self.carol)
        response = self.client.get(reverse("trip_detail", args=[trip.pk]))
        self.assertContains(response, f'href="{self.url(self.alice)}"')
        self.assertNotContains(response, f'href="{self.url(self.carol)}"')
        self.assertContains(response, "(you)")


class SeedTests(TestCase):
    def test_graders_can_view_each_other_and_demo_friend_profiles(self):
        call_command("seed", stdout=StringIO())
        call_command("seed", stdout=StringIO())
        organizer = User.objects.get(username="admin@example.com")
        participant = User.objects.get(username="member@example.com")
        jordan = User.objects.get(username="jordan.lee@example.com")
        sam = User.objects.get(username="sam.rivera@example.com")

        self.client.force_login(organizer)
        response = self.client.get(reverse("traveler_profile", args=[participant.pk]))
        self.assertContains(response, "Max Member")
        self.assertContains(response, "Montreal")
        response = self.client.get(reverse("traveler_profile", args=[jordan.pk]))
        for text in ["Jordan Lee", "Seattle, WA", "hiking", "Banff", "carry-on"]:
            self.assertContains(response, text)

        self.client.force_login(participant)
        self.assertContains(
            self.client.get(reverse("traveler_profile", args=[organizer.pk])), "Olive Organizer"
        )
        # Sam has only sent the organizer a request, so the participant can't see Sam.
        self.assertEqual(
            self.client.get(reverse("traveler_profile", args=[sam.pk])).status_code, 403
        )
