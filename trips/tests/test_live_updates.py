"""#21: itinerary actions update in place with htmx, and still work without JavaScript.

htmx marks its requests with the `HX-Request: true` header. For those, the server answers
with only the itinerary section (templates/trips/_itinerary.html) instead of a redirect.
"""

from django.urls import reverse

from trips.models import ItineraryItem
from trips.tests.test_itinerary_approvals import ApprovalTestBase

Status = ItineraryItem.Status
HTMX = {"HTTP_HX_REQUEST": "true"}
ALREADY = "already approved, rejected, or withdrawn"


class LiveUpdateTestBase(ApprovalTestBase):
    def withdraw_url(self, proposal):
        return reverse("proposal_withdraw", args=[self.trip.pk, proposal.pk])

    def assert_itinerary_fragment(self, response):
        """An htmx answer: the itinerary section alone, not a whole page or a redirect."""
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "trips/_itinerary.html")
        self.assertTemplateNotUsed(response, "base.html")
        self.assertContains(response, 'id="itinerary"', count=1)
        self.assertNotContains(response, "<html")


class TripPageWiringTests(LiveUpdateTestBase):
    def test_page_loads_htmx_from_our_own_static_files(self):
        self.client.force_login(self.organizer)
        response = self.client.get(self.detail_url)
        self.assertContains(response, "/static/js/htmx.min.js")

    def test_buttons_post_with_htmx_and_still_work_as_plain_forms(self):
        self.client.force_login(self.organizer)
        response = self.client.get(self.detail_url)
        self.assertContains(response, 'id="itinerary" hx-target="this" hx-swap="outerHTML"')
        for url in (self.approve_url(self.add), self.reject_url(self.add)):
            # Same address for both: htmx when JavaScript is on, a normal post when it's off.
            self.assertContains(response, f'method="post" action="{url}" hx-post="{url}"')

    def test_participant_withdraw_button_uses_htmx(self):
        self.client.force_login(self.participant)
        response = self.client.get(self.detail_url)
        url = self.withdraw_url(self.add)
        self.assertContains(response, f'method="post" action="{url}" hx-post="{url}"')


class ApproveRejectLiveTests(LiveUpdateTestBase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.organizer)

    def test_approve_with_htmx_returns_updated_itinerary_with_message(self):
        response = self.client.post(self.approve_url(self.add), **HTMX)
        self.assert_itinerary_fragment(response)
        self.assertContains(response, "Approved: added “Fado night” to the itinerary.")
        self.add.refresh_from_db()
        self.assertEqual(self.add.status, Status.APPROVED)
        # The Approve button for it is gone; the other two suggestions are still waiting.
        self.assertNotContains(response, self.approve_url(self.add))
        self.assertContains(response, "2 suggestions waiting for your review")

    def test_each_kind_of_approval_works_with_htmx(self):
        self.client.post(self.approve_url(self.edit), **HTMX)
        self.item.refresh_from_db()
        self.assertEqual(self.item.title, "Tram 28 at sunrise")
        response = self.client.post(self.approve_url(self.remove), **HTMX)
        self.assert_itinerary_fragment(response)
        self.assertFalse(self.exists(self.item))
        self.assertNotContains(response, "<strong>Tram 28 at sunrise</strong>")

    def test_reject_with_htmx_returns_updated_itinerary_with_message(self):
        response = self.client.post(self.reject_url(self.edit), **HTMX)
        self.assert_itinerary_fragment(response)
        self.assertContains(response, "Suggestion rejected. The itinerary is unchanged.")
        self.assertFalse(self.exists(self.edit))
        self.assertNotContains(response, "Tram 28 at sunrise")

    def test_without_htmx_approve_and_reject_still_redirect(self):
        response = self.client.post(self.approve_url(self.add))
        self.assertRedirects(response, self.detail_url)
        response = self.client.post(self.reject_url(self.edit), follow=True)
        self.assertRedirects(response, self.detail_url)
        self.assertContains(response, "Suggestion rejected.")
        # The full page shows the message once (top of page), not again in the itinerary.
        self.assertContains(response, "Suggestion rejected.", count=1)

    def test_approve_outside_trip_dates_shows_error_in_place(self):
        self.add.date = self.trip.end_date.replace(year=2030)
        self.add.save()
        response = self.client.post(self.approve_url(self.add), **HTMX)
        self.assert_itinerary_fragment(response)
        self.assertContains(response, "outside the trip dates")
        self.add.refresh_from_db()
        self.assertEqual(self.add.status, Status.PROPOSED)


class AlreadyHandledTests(LiveUpdateTestBase):
    """Step 8: someone acts on a suggestion from a page that is out of date."""

    def test_organizer_approves_something_the_participant_already_withdrew(self):
        urls = (self.approve_url(self.add), self.reject_url(self.add))
        self.add.delete()  # withdrawn in another tab
        self.client.force_login(self.organizer)
        for url in urls:
            response = self.client.post(url, **HTMX)
            self.assert_itinerary_fragment(response)
            self.assertContains(response, ALREADY)

    def test_participant_withdraws_something_the_organizer_already_approved(self):
        self.add.status = Status.APPROVED
        self.add.save()
        self.client.force_login(self.participant)
        response = self.client.post(self.withdraw_url(self.add), **HTMX)
        self.assert_itinerary_fragment(response)
        self.assertContains(response, ALREADY)
        self.assertTrue(self.exists(self.add))  # still in the itinerary
        self.assertContains(response, "Fado night")

    def test_participant_withdraws_something_the_organizer_already_rejected(self):
        url = self.withdraw_url(self.edit)
        self.edit.delete()
        self.client.force_login(self.participant)
        response = self.client.post(url, follow=True)
        self.assertRedirects(response, self.detail_url)
        self.assertContains(response, ALREADY)

    def test_already_handled_does_not_leak_other_trips_to_outsiders(self):
        urls = (self.approve_url(self.add), self.reject_url(self.add), self.withdraw_url(self.add))
        self.add.delete()
        self.client.force_login(self.outsider)
        for url in urls:
            self.assertEqual(self.client.post(url, **HTMX).status_code, 404)


class WithdrawLiveTests(LiveUpdateTestBase):
    def test_withdraw_with_htmx_returns_updated_itinerary(self):
        self.client.force_login(self.participant)
        response = self.client.post(self.withdraw_url(self.remove), **HTMX)
        self.assert_itinerary_fragment(response)
        self.assertContains(response, "Suggestion withdrawn.")
        self.assertFalse(self.exists(self.remove))
        self.assertNotContains(response, "Too touristy")


class LivePermissionTests(LiveUpdateTestBase):
    """htmx requests get the same permission checks as normal ones."""

    def test_participant_cannot_approve_or_reject_with_htmx(self):
        self.client.force_login(self.participant)
        for url in (self.approve_url(self.add), self.reject_url(self.add)):
            self.assertEqual(self.client.post(url, **HTMX).status_code, 403)
        self.add.refresh_from_db()
        self.assertEqual(self.add.status, Status.PROPOSED)

    def test_cannot_withdraw_someone_elses_suggestion_with_htmx(self):
        self.client.force_login(self.organizer)
        self.assertEqual(self.client.post(self.withdraw_url(self.add), **HTMX).status_code, 403)
        self.assertTrue(self.exists(self.add))

    def test_logged_out_htmx_request_is_not_processed(self):
        response = self.client.post(self.approve_url(self.add), **HTMX)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])
        self.add.refresh_from_db()
        self.assertEqual(self.add.status, Status.PROPOSED)
