"""#20 (#29, #30, #31): generate an itinerary with AI.

OpenRouter is never called: every test replaces `httpx.post` with a fake.
"""

import datetime
import json
from unittest import mock

import httpx
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from accounts.models import Profile
from trips import ai
from trips.models import AIGeneration, ItineraryItem, Membership, Trip

START = datetime.date(2027, 6, 10)
END = datetime.date(2027, 6, 12)
FAKE_KEY = "sk-or-test-key-not-real"


def openrouter_reply(content, status=200):
    """A fake OpenRouter HTTP response whose message text is `content`."""
    if not isinstance(content, str):
        content = json.dumps(content)
    return httpx.Response(
        status,
        json={"choices": [{"message": {"content": content}}]},
        request=httpx.Request("POST", ai.OPENROUTER_URL),
    )


GOOD_ITEMS = {
    "items": [
        {
            "date": "2027-06-10",
            "time": "09:30",
            "title": "Pastéis de Belém",
            "location": "Belém",
            "notes": "Go early",
        },
        {"date": "2027-06-11", "time": None, "title": "Tram 28", "location": "", "notes": ""},
        {
            "date": "2027-06-12",
            "time": "19:00",
            "title": "Fado night",
            "location": "Alfama",
            "notes": "",
        },
    ]
}


@override_settings(OPENROUTER_API_KEY=FAKE_KEY, OPENROUTER_MODEL="test/model")
class AITestBase(TestCase):
    def setUp(self):
        self.organizer = self.make_user(
            "org@example.com", "Olive", "food tours, hiking", "splurges on food"
        )
        self.participant = self.make_user("part@example.com", "Max", "museums", "prefers hostels")
        self.decliner = self.make_user("no@example.com", "Nadia", "skydiving", "luxury only")
        self.outsider = self.make_user("out@example.com", "Otto", "", "")
        self.trip = Trip.objects.create(
            organizer=self.organizer,
            destination="Lisbon",
            start_date=START,
            end_date=END,
            budget=1500,
            description="A long weekend",
        )
        Membership.objects.create(
            trip=self.trip, user=self.organizer, role=Membership.Role.ORGANIZER
        )
        Membership.objects.create(trip=self.trip, user=self.participant)
        Membership.objects.create(trip=self.trip, user=self.decliner, rsvp=Membership.Rsvp.NO)
        self.url = reverse("ai_generate", args=[self.trip.pk])
        self.detail = reverse("trip_detail", args=[self.trip.pk])
        # Safety net: no test may reach the network.
        patcher = mock.patch("trips.ai.httpx.post", side_effect=AssertionError("unmocked"))
        self.post = patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def make_user(email, name, interests, preferences):
        user = User.objects.create_user(
            email, email=email, password="pw-strong-123", first_name=name
        )
        Profile.objects.create(
            user=user, display_name=name, interests=interests, trip_preferences=preferences
        )
        return user

    def ai_items(self):
        return ItineraryItem.objects.filter(trip=self.trip, source=ItineraryItem.Source.AI)


class GenerateServiceTests(AITestBase):
    def test_success_returns_valid_items(self):
        self.post.side_effect = None
        self.post.return_value = openrouter_reply(GOOD_ITEMS)
        items = ai.generate_itinerary(self.trip)
        self.assertEqual([i.title for i in items], ["Pastéis de Belém", "Tram 28", "Fado night"])
        self.assertEqual(items[0].time, datetime.time(9, 30))
        self.assertIsNone(items[1].time)
        self.assertEqual(self.post.call_count, 1)

    def test_request_is_server_side_with_key_model_format_and_timeout(self):
        self.post.side_effect = None
        self.post.return_value = openrouter_reply(GOOD_ITEMS)
        ai.generate_itinerary(self.trip)
        args, kwargs = self.post.call_args
        self.assertEqual(args[0], "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(kwargs["headers"]["Authorization"], f"Bearer {FAKE_KEY}")
        self.assertEqual(kwargs["json"]["model"], "test/model")
        self.assertEqual(kwargs["json"]["response_format"]["type"], "json_schema")
        self.assertEqual(kwargs["timeout"], 30)

    def test_prompt_has_trip_and_member_preferences_but_no_names(self):
        prompt = "\n".join(m["content"] for m in ai.build_messages(self.trip))
        for text in (
            "Lisbon",
            "2027-06-10",
            "2027-06-12",
            "3 days",
            "$1,500",
            "A long weekend",
            "food tours, hiking",
            "splurges on food",
            "museums",
            "prefers hostels",
        ):
            self.assertIn(text, prompt)
        # The member who RSVP'd No is left out; names and emails are never sent.
        for text in ("skydiving", "luxury only", "Olive", "Max", "@example.com"):
            self.assertNotIn(text, prompt)

    def test_items_outside_trip_dates_and_malformed_items_are_dropped(self):
        content = {
            "items": [
                *GOOD_ITEMS["items"],
                {
                    "date": "2027-06-09",
                    "time": None,
                    "title": "Day before",
                    "location": "",
                    "notes": "",
                },
                {
                    "date": "2027-06-13",
                    "time": None,
                    "title": "Day after",
                    "location": "",
                    "notes": "",
                },
                {
                    "date": "not a date",
                    "time": None,
                    "title": "Bad date",
                    "location": "",
                    "notes": "",
                },
                {
                    "date": "2027-06-11",
                    "time": "25:99",
                    "title": "Bad time",
                    "location": "",
                    "notes": "",
                },
                {"date": "2027-06-11", "time": None, "title": "   ", "location": "", "notes": ""},
                "not even an object",
            ]
        }
        items = ai.parse_items(json.dumps(content), self.trip)
        self.assertEqual(len(items), 3)

    def test_code_fenced_json_is_accepted(self):
        items = ai.parse_items(f"```json\n{json.dumps(GOOD_ITEMS)}\n```", self.trip)
        self.assertEqual(len(items), 3)

    def test_retries_once_after_timeout_then_succeeds(self):
        self.post.side_effect = [httpx.ReadTimeout("slow"), openrouter_reply(GOOD_ITEMS)]
        self.assertEqual(len(ai.generate_itinerary(self.trip)), 3)
        self.assertEqual(self.post.call_count, 2)

    def test_retries_once_after_bad_output_then_succeeds(self):
        self.post.side_effect = [
            openrouter_reply("Sure! Here's a plan..."),
            openrouter_reply(GOOD_ITEMS),
        ]
        self.assertEqual(len(ai.generate_itinerary(self.trip)), 3)
        self.assertEqual(self.post.call_count, 2)

    def assert_fails_after_two_attempts(self, side_effect):
        self.post.side_effect = side_effect
        with self.assertRaises(ai.AIItineraryError):
            ai.generate_itinerary(self.trip)
        self.assertEqual(self.post.call_count, 2)

    def test_timeout_twice_fails(self):
        self.assert_fails_after_two_attempts(httpx.ReadTimeout("slow"))

    def test_service_down_fails(self):
        self.assert_fails_after_two_attempts(httpx.ConnectError("down"))

    def test_http_error_status_fails(self):
        self.assert_fails_after_two_attempts(
            [openrouter_reply("{}", status=503), openrouter_reply("{}", status=500)]
        )

    def test_unusable_output_fails(self):
        for bad in (
            "not json",
            {"wrong": "shape"},
            {"items": "nope"},
            {"items": []},
            {
                "items": [
                    {
                        "date": "2030-01-01",
                        "time": None,
                        "title": "Way off",
                        "location": "",
                        "notes": "",
                    }
                ]
            },
        ):
            with self.subTest(bad=bad):
                self.post.reset_mock()
                self.assert_fails_after_two_attempts([openrouter_reply(bad), openrouter_reply(bad)])

    def test_response_without_message_fails(self):
        broken = httpx.Response(
            200, json={"choices": []}, request=httpx.Request("POST", ai.OPENROUTER_URL)
        )
        self.assert_fails_after_two_attempts([broken, broken])

    @override_settings(OPENROUTER_API_KEY="")
    def test_missing_key_fails_without_calling(self):
        with self.assertRaises(ai.AIItineraryError):
            ai.generate_itinerary(self.trip)
        self.post.assert_not_called()


class GenerateViewTests(AITestBase):
    def generate(self, *replies):
        self.post.side_effect = list(replies)
        return self.client.post(self.url)

    def test_organizer_sees_button_participant_does_not(self):
        self.client.force_login(self.organizer)
        self.assertContains(self.client.get(self.detail), "Generate itinerary with AI")
        self.client.force_login(self.participant)
        response = self.client.get(self.detail)
        self.assertNotContains(response, "Generate itinerary with AI")
        self.assertNotContains(response, self.url)

    def test_requires_login_and_post(self):
        self.assertRedirects(self.client.post(self.url), f"{reverse('login')}?next={self.url}")
        self.client.force_login(self.organizer)
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.post.assert_not_called()

    def test_participant_gets_error_page(self):
        self.client.force_login(self.participant)
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 403)
        self.post.assert_not_called()

    def test_non_member_gets_not_found(self):
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.post(self.url).status_code, 404)
        self.post.assert_not_called()

    def test_success_saves_items_as_ai_proposals(self):
        self.client.force_login(self.organizer)
        response = self.generate(openrouter_reply(GOOD_ITEMS))
        self.assertRedirects(response, self.detail, fetch_redirect_response=False)
        items = self.ai_items()
        self.assertEqual(items.count(), 3)
        for item in items:
            self.assertEqual(item.status, ItineraryItem.Status.PROPOSED)
            self.assertEqual(item.kind, ItineraryItem.Kind.ADD)
            self.assertIsNone(item.proposed_by)
        self.assertEqual(AIGeneration.objects.get().item_count, 3)
        page = self.client.get(self.detail)
        self.assertContains(page, "The AI suggested 3 items.")
        self.assertContains(page, "Suggested by AI")
        self.assertContains(page, "Fado night")

    def test_organizer_can_approve_an_ai_item(self):
        self.client.force_login(self.organizer)
        self.generate(openrouter_reply(GOOD_ITEMS))
        item = self.ai_items().get(title="Tram 28")
        self.client.post(reverse("proposal_approve", args=[self.trip.pk, item.pk]))
        item.refresh_from_db()
        self.assertEqual(item.status, ItineraryItem.Status.APPROVED)

    def test_failure_saves_nothing_and_shows_friendly_error(self):
        self.client.force_login(self.organizer)
        for replies in (
            [httpx.ReadTimeout("slow"), httpx.ReadTimeout("slow")],
            [httpx.ConnectError("down"), httpx.ConnectError("down")],
            [openrouter_reply("garbage"), openrouter_reply({"items": []})],
        ):
            with self.subTest(replies=replies):
                response = self.generate(*replies)
                self.assertRedirects(response, self.detail, fetch_redirect_response=False)
                self.assertContains(self.client.get(self.detail), escape(ai.FRIENDLY_ERROR))
        self.assertEqual(self.ai_items().count(), 0)
        self.assertEqual(AIGeneration.objects.count(), 0)

    def test_retry_keeps_only_the_successful_answer(self):
        self.client.force_login(self.organizer)
        half_bad = {
            "items": [
                {
                    "date": "2030-01-01",
                    "time": None,
                    "title": "Way off",
                    "location": "",
                    "notes": "",
                }
            ]
        }
        self.generate(openrouter_reply(half_bad), openrouter_reply(GOOD_ITEMS))
        self.assertEqual(
            sorted(self.ai_items().values_list("title", flat=True)),
            ["Fado night", "Pastéis de Belém", "Tram 28"],
        )

    def test_trip_without_dates_cannot_generate(self):
        self.trip.start_date = self.trip.end_date = None
        self.trip.save()
        self.client.force_login(self.organizer)
        page = self.client.get(self.detail)
        self.assertContains(page, "Add the trip's start and end dates first.")
        self.assertContains(page, "disabled>Generate itinerary with AI")
        self.client.post(self.url)
        self.post.assert_not_called()
        self.assertEqual(self.ai_items().count(), 0)

    def test_api_key_never_appears_on_the_page(self):
        self.client.force_login(self.organizer)
        self.generate(openrouter_reply(GOOD_ITEMS))
        self.assertNotContains(self.client.get(self.detail), FAKE_KEY)


class DailyLimitTests(AITestBase):
    def use(self, count, when=None):
        for _ in range(count):
            row = AIGeneration.objects.create(user=self.organizer, trip=self.trip)
            if when is not None:
                AIGeneration.objects.filter(pk=row.pk).update(created_at=when)

    def test_limit_is_five_by_default(self):
        self.assertEqual(ai.daily_usage(self.organizer).limit, 5)

    def test_shows_remaining_uses(self):
        self.use(2)
        self.client.force_login(self.organizer)
        self.assertContains(self.client.get(self.detail), "3 of 5 left today")

    def test_at_limit_button_is_disabled_and_post_is_refused(self):
        self.use(5)
        self.client.force_login(self.organizer)
        page = self.client.get(self.detail)
        self.assertContains(page, "disabled>Generate itinerary with AI")
        self.assertContains(page, "You've used all 5 for today. Resets at midnight")
        response = self.client.post(self.url)
        self.assertRedirects(response, self.detail, fetch_redirect_response=False)
        self.post.assert_not_called()
        self.assertContains(self.client.get(self.detail), "after midnight")

    def test_failed_generations_do_not_count(self):
        self.use(4)
        self.client.force_login(self.organizer)
        self.post.side_effect = httpx.ConnectError("down")
        self.client.post(self.url)
        self.assertEqual(ai.daily_usage(self.organizer).used, 4)

    def test_fifth_success_reaches_the_limit(self):
        self.use(4)
        self.client.force_login(self.organizer)
        self.post.side_effect = None
        self.post.return_value = openrouter_reply(GOOD_ITEMS)
        self.client.post(self.url)
        self.assertTrue(ai.daily_usage(self.organizer).reached)

    def test_limit_resets_the_next_day(self):
        yesterday = timezone.now() - datetime.timedelta(days=1, hours=1)
        self.use(5, when=yesterday)
        usage = ai.daily_usage(self.organizer)
        self.assertEqual(usage.used, 0)
        self.assertFalse(usage.reached)
        self.assertEqual(timezone.localtime(usage.resets_at).hour, 0)

    def test_limit_is_per_user(self):
        self.use(5)
        self.assertEqual(ai.daily_usage(self.participant).used, 0)

    def test_usage_survives_deleting_the_trip(self):
        self.use(5)
        self.trip.delete()
        self.assertTrue(ai.daily_usage(self.organizer).reached)

    @override_settings(AI_DAILY_GENERATION_LIMIT=2)
    def test_limit_is_set_in_one_place(self):
        self.use(2)
        self.assertTrue(ai.daily_usage(self.organizer).reached)
