# Sprint 4: AI itinerary, dashboard, and friend profiles

**Goal:** ship the AI itinerary generator (a required feature and one of our three
technical-challenge items), show each user what needs their attention on the trips
dashboard, let travelers view friends' profiles, and get production ready for the A/B bot
run.

> This report reflects `main` on Dec 11 at 11:30pm ET. Graders read `main` at the deadline.

## What shipped

| Story | Pull request | Built by |
| --- | --- | --- |
| [#20 Generate an itinerary with AI](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/20) with [#29](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/29), [#30](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/30), [#31](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/31) | [#48](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/48) | bekluoo |
| [#18 Dashboard: see what needs my attention](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/18) | [#51](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/51) | bekluoo |
| [#19 View a friend's travel profile](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/19) | [#54](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/54) | natashapirani5 |

- **AI itinerary (#20):** the organizer clicks **Generate itinerary with AI** on a trip.
  The server sends OpenRouter the trip and members' interests and preferences, checks the
  JSON answer with Pydantic, and saves valid items as **proposed** suggestions ("Suggested
  by AI") that the organizer approves or rejects like any other. Timeouts, outages, and bad
  answers are retried once, then show a friendly error with nothing saved. Each user gets 5
  generations a day, stored in the database. Migration `trips/0004_ai_itinerary`. Details in
  [`technical.md`](../technical.md).
- **Dashboard (#18):** each trip card shows the user's role (Organizer or Participant),
  their RSVP, a highlighted "Invite waiting for your reply" with a **Respond to invite**
  button, and the number of suggestions waiting for the organizer.
- **Friend profiles (#19):** a read-only profile page at `/travelers/<id>/` (name, home
  city, interests, wishlist, trip preferences; never email), visible only to friends and
  people on the same trip. Names in the friends list and "Who's going" link to it.

## What works on staging and production now

- Staging: [https://travel-planner-staging-9e6n.onrender.com](https://travel-planner-staging-9e6n.onrender.com)
- Production: [https://travel-planner-production-1ad2.onrender.com](https://travel-planner-production-1ad2.onrender.com)

Checked on Dec 11, 2026:

- [x] CI passes on `main` after the AI and dashboard merges (`5248c2c`)
- [x] Production was promoted (Manual Deploy) after the merges, so it now has RSVP (#16)
  from Sprint 3 plus everything above. `/healthz` is OK on both sites, and the RSVP
  (`/trips/<id>/respond/`), friend profile (`/travelers/<id>/`), and AI
  (`/trips/<id>/ai-itinerary/`) pages exist on both.
- [ ] Both grader accounts log in on staging and production
- [ ] The dashboard shows role and RSVP badges, and a friend's name opens their profile
- [ ] As `admin@example.com`, **Generate itinerary with AI** on the Montreal trip creates
  suggestions on staging and production (needs `OPENROUTER_API_KEY` set in Render)

## Working with agents

The agents were able to complete the objectives of the sprint for issues that were picked up, fortunately with little to no obstacles involved this week in the single issue we worked on (#19). Due to the short deadline this week and personal obligations, we decided to move the few remaining tasks (#21, #22, #52) to next week as part of the final submission.

## Remaining backlog

- [#22 A/B test bot run readiness](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/22):
  confirm the bot-run window, then reset production's A/B data (`abtest_reset`) beforehand.
  Production's stats already show about 700 visits, so we're checking with the course
  before resetting. Nobody on the team should open the production A/B page.
- [#21 Live updates without page reloads](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/21):
  not started; our third technical-challenge item is not shipped.
- [#52 UI/UX makeover](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/52) (bekluoo, open)
- [#53 Final check of main and production against every course requirement](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/53)
- [#35 Retrospective and final submission](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/35) (due Fri Dec 18)
