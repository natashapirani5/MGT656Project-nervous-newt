# Technical challenge

Planned items (see CLAUDE.md): structured LLM output with per-user limits, CI/CD, and
live updates with htmx. Each section is filled in when the item ships.

## 1. CI/CD (Sprint 1, production added in Sprint 2)

- **What:** GitHub Actions runs ruff, a migrations check, the test suite on Postgres 16,
  and a double seed on every PR and push to `main`. Render staging auto-deploys from
  `main`; production (`autoDeploy: false`) is promoted by a manual deploy.
- **Environments:**

  | | URL | Database (Neon) | Deploys |
  |---|---|---|---|
  | Staging | https://travel-planner-staging-9e6n.onrender.com | `Staging` branch | Automatically on every merge to `main` |
  | Production | https://travel-planner-production-1ad2.onrender.com | `production` branch | Only when a team member clicks **Manual Deploy** on Render |

  Each service has its own `DATABASE_URL` and `SECRET_KEY`, set only in Render's
  Environment tab (never committed). Both use the health check `/healthz`.
- **Files:** `.github/workflows/ci.yml`, `render.yaml`, `build.sh`
- **PRs:** [#1](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/1)
  (workflow, Render blueprint);
  [passing CI run on PR #1](https://github.com/natashapirani5/MGT656Project-nervous-newt/actions/runs/43359647484)
- **Release steps:**
  1. Open a PR. The `test` check (CI) must pass before it can merge.
  2. Merge to `main`. Render deploys staging automatically.
  3. Check the change on staging.
  4. On Render, open `travel-planner-production` and click
     **Manual Deploy → Deploy latest commit**.
  5. Check production: `/healthz` returns `{"status": "ok"}`, both grader accounts can log
     in, and `/1ead64a` and `/1ead64a/stats` load.
- **Migrations and seed:** the start command runs `migrate` and `seed` before gunicorn on
  every deploy (Render's free plan has no pre-deploy step), so both environments are always
  migrated and seeded.
- **Grader passwords:** `seed` reads them from `SEED_ORGANIZER_PASSWORD` and
  `SEED_PARTICIPANT_PASSWORD`, set per service in Render's Environment tab (never committed).
  Because the seed runs on every deploy, changing them there and redeploying is how to
  rotate them. If one is unset on a deployed site, that grader account is locked
  (unusable password); with `DJANGO_DEBUG=1` locally, a local-only password is used.
- **See it working:** the "CI" check on any pull request
  ([Actions tab](https://github.com/natashapirani5/MGT656Project-nervous-newt/actions));
  after a merge to `main`, Render's Events tab shows a new staging deploy and no new
  production deploy.
- **Branch protection:** `main` is protected (enabled Nov 13), so changes go through pull
  requests, and the `test` check is a required status check (enabled Nov 18), so a PR with
  failing tests or lint can't merge.

## 2. Structured LLM output + per-user AI limit (Sprint 4)

- **What:** on a trip page, the organizer clicks **Generate itinerary with AI**. The server
  sends OpenRouter the trip's destination, dates, budget, and description, plus each
  member's interests and trip preferences (members who RSVP'd No are left out; names and
  emails are never sent). OpenRouter is asked for JSON in a fixed format (a JSON schema in
  `response_format`), and every item is checked with a Pydantic model (date, time, title,
  location, notes). Valid items dated inside the trip become **proposed** itinerary items
  marked "Suggested by AI", so the organizer approves or rejects them like any other
  suggestion. The model is set by `OPENROUTER_MODEL` (default `openai/gpt-4o-mini`).
- **Failure handling:** each request has a 30-second timeout. Timeouts, connection
  errors, error responses, and unusable answers (not JSON, wrong shape, or no valid items
  inside the trip dates) are retried once. If the retry also fails, the page shows "We
  couldn't generate an itinerary right now. Please try again later." and nothing is saved:
  items are only written, in one transaction, after a fully checked answer. A missing
  `OPENROUTER_API_KEY` fails the same way without calling the service. Failures are logged
  to stdout without the key. Gunicorn's worker timeout is 90 seconds (`render.yaml`) so a
  timeout plus a retry can finish.
- **Daily limit:** each user can make 5 successful generations per day
  (`AI_DAILY_GENERATION_LIMIT` in `config/settings.py`, overridable by environment
  variable). Each success is stored as an `AIGeneration` row, so the count survives
  restarts and redeploys. Failed attempts don't count. The day resets at midnight Eastern
  time. At the limit the button is disabled and the page says when it resets; the server
  also refuses the request. The button is also disabled until the trip has start and end
  dates.
- **Security:** the key is read from the `OPENROUTER_API_KEY` environment variable (set in
  Render's Environment tab for staging and production), used only in the server-side
  request, and never rendered or committed.
- **Files:** `trips/ai.py` (prompt, OpenRouter call, Pydantic checks, retry, daily usage),
  `trips/views.py` (`ai_generate`), `trips/models.py` (`ItineraryItem.source`,
  `AIGeneration`), `trips/migrations/0004_ai_itinerary.py`, `templates/trips/detail.html`,
  `trips/tests/test_ai_itinerary.py`
- **PRs:** [#48](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/48)
- **See it working:** log in as `admin@example.com` on staging, open the Montreal trip,
  and click **Generate itinerary with AI**. Suggestions appear with a yellow "proposed"
  badge and "Suggested by AI"; approve or reject them. The counter next to the button
  shows how many generations are left today.

## 3. Live updates with htmx (final submission week)

- **What:** on a trip page, the main actions update only their part of the page, with no
  full reload, using [htmx](https://htmx.org) 2.0.11 (served from our own static files,
  `static/js/htmx.min.js`, not a CDN):
  - **Approve / Reject / Withdraw** a suggestion: the itinerary section refreshes in place
    with a confirmation message.
  - **Suggest an item** (participants): the form opens on the trip page. On success the new
    suggestion appears in the itinerary and the form clears; mistakes (e.g. a missing title,
    a date outside the trip) show next to the fields and keep what was typed.
  - **RSVP and availability:** the "Your response" form is in the sidebar. Saving updates
    "Your response", "Who's going" and "Which days work" together, and removes the
    "You're invited" banner once the person has answered.
- **How it works:** each form has both a normal `action` and an `hx-post` to the same URL.
  The view checks the `HX-Request` header: htmx gets back only the HTML for that section
  (a template partial, e.g. `trips/_itinerary.html`), and other sections that changed are
  sent alongside it as htmx out-of-band swaps; a normal post still redirects. So **with
  JavaScript off everything still works**, with a full page reload. Permission checks are
  the same for both.
- **Two people on the page at once:** the page keeps a short version code of the trip's
  state (a hash of the items, suggestions, RSVPs, availability and trip details;
  `trips/live.py`, no extra database column). While the tab is visible it asks
  `/trips/<id>/version/` every 30 seconds whether that code is still current; if another
  member has changed the trip, a **"This page is out of date… Refresh"** banner appears. It
  never reloads by itself, so nobody loses what they are typing. Each live action sends
  the page's code (`X-Trip-Version` header) and gets the new one back, so a person's own
  changes never trigger the banner.
- **Failure handling:**
  - Acting on a suggestion someone already approved, rejected or withdrew shows "That
    suggestion was already approved, rejected, or withdrawn…" and the current itinerary,
    instead of a Not Found page.
  - If a live update fails (server error) or the server can't be reached, a red notice
    says the change wasn't saved and offers Refresh (`static/js/live.js`). The background
    check stays silent when it fails (e.g. while the free Render server wakes up).
  - If the person's login expired, their next click goes to the login page and returns to
    the trip afterwards, instead of pasting the login page into the trip page. The
    background check never navigates away, so anything half-typed is kept.
  - Double clicks: each button is disabled while its request is in flight
    (`hx-disabled-elt`).
- **Known limits (deliberate):** updates are not pushed instantly to other people's
  screens; they see the banner within about 30 seconds and refresh. Instant push would
  need WebSockets (Django Channels plus Redis), which is out of proportion for a trip
  planner on a free hosting plan. The organizer's own add/edit/remove pages and the AI
  button still use normal page loads.
  A suggestion id that never existed (only reachable by typing a URL by hand) gets the same
  "already approved, rejected, or withdrawn" message as one that was handled: rejected and
  withdrawn suggestions are deleted, so the two can't be told apart. Nothing changes either
  way, and ids from other trips still get Not Found.
- **Files:** `trips/views.py` (`_is_htmx`, `_itinerary_context`, `_itinerary_response`,
  `_response_context`, `propose_add`, `trip_respond`, `proposal_*`, `trip_version`),
  `trips/live.py`, `static/js/live.js`, `templates/trips/_itinerary.html`,
  `_suggest_form.html`, `_response_panel.html`, `_respond_fields.html`,
  `_invite_banner.html`, `_trip_watch.html`, `templates/_messages.html`,
  `trips/tests/test_live_updates.py`
- **PRs:** [#57](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/57)
- **See it working (staging):**
  1. Log in as the participant (`member@example.com`), open the Montreal trip, click
     **Suggest an item**, leave the title empty to see the error, then send one: it
     appears in the itinerary without the page reloading. Change your RSVP in the sidebar
     and watch "Who's going" update.
  2. In a second browser (or a private window) log in as the organizer
     (`admin@example.com`) and approve that suggestion: the itinerary updates in place.
  3. Back in the participant's window, within 30 seconds the "This page is out of date"
     banner appears. Click **Withdraw** on the suggestion before refreshing: it explains
     that it was already approved.

## Testing strategy

- Django `TestCase` tests per app: views (incl. permissions), forms, management commands.
- A/B page: every case required by the spec (`abtest/tests/test_abtest.py`).
- Permissions are tested on every page that changes data: the organizer, a participant
  (403), someone not on the trip (404), and a logged-out visitor (redirect to login).
- Itinerary (`trips/tests/test_itinerary_items.py`, `test_itinerary_proposals.py`,
  `test_itinerary_approvals.py`): adding, editing, and removing items; each kind of
  suggestion; approving and rejecting; dates outside the trip; and that an older suggestion
  can't undo an approved change.
- RSVP and availability (`trips/tests/test_trip_respond.py`), dashboard
  (`trips/tests/test_dashboard.py`), friends (`friends/tests/test_friends.py`), and friend
  profiles (`accounts/tests/test_traveler_profile.py`), including who may see a profile.
- Seed (`accounts/tests/test_accounts.py`): running it twice creates no duplicates, and it
  doesn't fail when graders have added items, trips, or suggestions that match the seeded
  ones. This matters because the seed runs on every deploy.
- CI runs the whole suite on Postgres 16, plus lint, a migrations check, and the seed twice.
- AI itinerary (`trips/tests/test_ai_itinerary.py`): `httpx.post` is replaced with a fake
  in every test (an unmocked call fails the test), so tests never reach OpenRouter and need
  no key. They cover success, the request format, the prompt contents, dropping items
  outside the trip dates and malformed items, retry then success, timeouts, the service
  being down, error responses, unusable answers, a missing key, no partial saves,
  permissions, and the daily limit (including the reset and that failures don't count).
- Live updates (`trips/tests/test_live_updates.py`): each action is tested twice, as an
  htmx request (`HX-Request` header; checks that only the section comes back, with the
  right message) and as a normal post (redirect), plus: errors keep what was typed, the
  out-of-date banner (which changes alter the version code, the 30-second check, own
  actions vs. someone else's), already-handled suggestions, and permissions for htmx
  requests (participant 403, outsider 404, logged out redirected).
- Not tested: the real model's answer quality, which we check by hand on staging.
- Not in the automated suite: browser-level behavior (the JavaScript in
  `static/js/live.js`, Bootstrap's open/close of the forms, htmx's swapping). We checked
  these by hand during development with a Playwright script in a real browser (desktop
  and phone sizes, JavaScript on and off, two users at once, simulated server errors and
  lost connection), but it isn't committed or run in CI.

![Events tab – view 1](sprints/img/Issue40proof1.png)
![Events tab – view 2](sprints/img/Issue40proof2.png)
