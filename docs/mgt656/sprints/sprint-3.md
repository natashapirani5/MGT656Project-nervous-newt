# Sprint 3: collaborative itinerary

**Goal:** let a trip's group build the itinerary together (the organizer manages items,
participants propose changes, the organizer approves or rejects them), let invitees
respond with availability and an RSVP, and start the AI itinerary generator.

> This report reflects `main` on Dec 2 at 10pm ET. Graders read `main` at the deadline.

## What shipped

**Collaborative itinerary** ([#17](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/17), closed), built by seanng0 in three
stacked pull requests:


| Story                                                                                                                  | Pull request                                                                |
| ---------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| [#26 Organizer adds, edits, and removes items](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/26) | [#45](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/45) |
| [#27 Participants propose changes](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/27)             | [#46](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/46) |
| [#28 Organizer approves or rejects proposals](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/28)  | [#47](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/47) |


- **Organizer:** add, edit, and remove itinerary items from the trip page. Item dates must
fall within the trip dates. Items the organizer adds are approved straight away.
- **Participants:** suggest a new item, a change to an item (shown as old → new values), or
removing an item (with a reason), and withdraw their own suggestions. Nothing changes until
the organizer decides.
- **Organizer review:** "N suggestions waiting for your review", with Approve and Reject on
each. Approval is refused if a suggestion now falls outside the trip dates, and an older
suggestion can't undo a change that was already approved.
- **Permissions:** participants get the 403 page for organizer-only actions; people not on
the trip get 404.
- **Seed data:** the seeded Montreal trip includes participant suggestions, so graders can
approve or reject them right away. Running seed twice still creates no duplicates.
- **Database:** migration `trips/0002_itinerary_proposals`.

**Respond to an invite: availability and RSVP** ([#16](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/16), closed), built by
vicschen in [#49](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/49): Merged and live on staging; production gets it in the
first Sprint 4 release.

- **Invitees:** a "Respond to invite" prompt on the trip page and dashboard. They answer yes,
no, or maybe (with an optional condition) and mark which trip days they're available.
- **Group view:** "Who's going" shows each member's RSVP, and "Which days work" shows how
many people can make each day of the trip.
- **Seed data:** both grader accounts have availability on the seeded trip (the participant
can't make the last day), so the per-day counts show right away.
- **Database:** migration `trips/0003_availability`.

## Not finished this sprint

- [#48 Generate an itinerary with AI](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/48) (bekluoo; for [#20](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/20),
[#29](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/29), [#30](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/30), [#31](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/31)) was closed without
merging on Dec 2. The AI itinerary moves to Sprint 4 (see below). When it comes back, its
migration must follow `trips/0003_availability`, and `OPENROUTER_API_KEY` must be set in
Render for staging and production.

## What works on staging and production now

- Staging: [https://travel-planner-staging-9e6n.onrender.com](https://travel-planner-staging-9e6n.onrender.com)
- Production: [https://travel-planner-production-1ad2.onrender.com](https://travel-planner-production-1ad2.onrender.com)

Checked on Dec 2, 2026:

- [x] CI passes on `main` after the itinerary and RSVP merges (`2d9a860`)
- [x] `/healthz` returns OK on both (the first request after idle takes about a minute on
  Render's free tier)
- [x] The itinerary pages (`/trips/<id>/items/new/`, `/trips/<id>/items/propose/`) exist on
  both sites, so staging deployed the merge and production was promoted
- [x] `/login/`, `/1ead64a`, and `/1ead64a/stats` load on both
- [x] both grader accounts log in on staging and production
- [x] as `admin@example.com`, add an item and approve a suggestion on the Montreal
  trip; as `member@example.com`, suggest a change
- [x] The RSVP page (`/trips/<id>/respond/`) exists on staging

- Not yet on production: RSVP (#49) is merged and live on staging, but production hasn't
been redeployed since the merge. Promoting it is the first Sprint 4 task (see below).

## Working with agents

The agent was able to successfully review the objectives of each sprint and confirm whether the objectives were complete prior to report generation. The agent was able to identify failed tests and unmerged branches, and flag these prior to report generation and submission, and it was also able to recommend fixes for the failures. Based on this, we were able to understand the team's bandwidth and determine whether issue #49 should be moved to Sprint #4. It also identified that Issue #49 required a manual deploy because it was not showing up in production. We have decided to move this to sprint 4.

## Backlog changes for Sprint 4

- **Closed in Sprint 3:** #17 and its sub-issues #26, #27, #28.
- **Moved to Sprint 4 (unfinished, not deleted):**
[#20 Generate an itinerary with AI](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/20) with [#29](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/29),
[#30](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/30), [#31](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/31) (PR #48 closed unmerged)
- **Release to production (first Sprint 4 task):** Manual Deploy of production in Render so
RSVP ([#16](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/16), PR #49) is live there, then check `/trips/<id>/respond/` as
`member@example.com`.
- **Done this sprint:** [#16](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/16) (RSVP), [#17](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/17) and
[#26](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/26)–[#28](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/28) (itinerary)
- **Already planned for Sprint 4:** [#18 Dashboard: see what needs my attention](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/18),
[#19 View a friend's travel profile](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/19),
[#21 Live updates without page reloads](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/21),
[#22 A/B test bot run readiness](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/22), and
[#34 Sprint 4 report and submission](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/34)
- **Risk:** the AI feature is required and is one of our three technical-challenge items.
Sprint 4 (due Fri Dec 11) now holds AI, live updates, the dashboard, and the A/B bot run.

