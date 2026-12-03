# Sprint 3: collaborative itinerary

**Goal:** let a trip's group build the itinerary together (the organizer manages items,
participants propose changes, the organizer approves or rejects them), let invitees
respond with availability and an RSVP, and start the AI itinerary generator.

> TODO(team): this report reflects `main` on Dec 2 at 8:30pm ET. If #48 or #49 merges before
> the 11:59pm ET deadline, move it from "In review" to "What shipped" and tick its staging
> check. Graders read `main` at the deadline.

## What shipped

**Collaborative itinerary** ([#17](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/17), closed), built by seanng0 in three
stacked pull requests:

| Story | Pull request |
|---|---|
| [#26 Organizer adds, edits, and removes items](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/26) | [#45](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/45) |
| [#27 Participants propose changes](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/27) | [#46](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/46) |
| [#28 Organizer approves or rejects proposals](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/28) | [#47](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/47) |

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

## In review at the time of writing (Dec 2, 8:30pm ET)

- [#48 Generate an itinerary with AI](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/48) (bekluoo; closes [#20](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/20),
  [#29](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/29), [#30](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/30), [#31](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/31)): CI passing, waiting for a
  review. Before it works on the deployed sites, `OPENROUTER_API_KEY` must be set in Render
  for staging and production.
- [#49 Respond to an invite: availability and RSVP](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/49) (vicschen; closes
  [#16](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/16)): CI failing. The migration is now in `trips/migrations/`, but the trip page,
  dashboard and respond templates lost their HTML tags when uploaded, so 10 existing tests
  fail, and the respond template and its test file are missing their `.html` / `.py`
  extensions. It will also need its `trips/0003` migration renumbered or merged with #48's
  `trips/0003_ai_itinerary`, whichever merges second.

## What works on staging and production now

- Staging: https://travel-planner-staging-9e6n.onrender.com
- Production: https://travel-planner-production-1ad2.onrender.com

Checked on Dec 2, 2026:

- [x] CI passes on `main` after the itinerary merges (`f650e88`)
- [x] `/healthz` returns OK on both (the first request after idle takes about a minute on
  Render's free tier)
- [x] The itinerary pages (`/trips/<id>/items/new/`, `/trips/<id>/items/propose/`) exist on
  both sites, so staging deployed the merge and production was promoted
- [x] `/login/`, `/1ead64a`, and `/1ead64a/stats` load on both
- [ ] TODO(team): both grader accounts log in on staging and production
- [ ] TODO(team): as `admin@example.com`, add an item and approve a suggestion on the Montreal
  trip; as `member@example.com`, suggest a change

## Working with agents

TODO(team): one concrete thing that worked or didn't when working with agents this sprint,
and what you changed as a result. (Team reflection, not drafted by the agent.)

## Backlog changes for Sprint 4

- **Closed in Sprint 3:** #17 and its sub-issues #26, #27, #28.
- **Moved to Sprint 4 (unfinished, not deleted)** unless merged before the deadline:
  - [#16 Respond to an invite: availability and RSVP](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/16) (PR #49)
  - [#20 Generate an itinerary with AI](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/20) with [#29](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/29),
    [#30](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/30), [#31](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/31) (PR #48)
- **Already planned for Sprint 4:** [#18 Dashboard: see what needs my attention](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/18),
  [#19 View a friend's travel profile](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/19),
  [#21 Live updates without page reloads](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/21),
  [#22 A/B test bot run readiness](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/22), and
  [#34 Sprint 4 report and submission](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/34)
- **Risk:** the AI feature is required and is one of our three technical-challenge items.
  If it slips, Sprint 4 (due Fri Dec 11) holds AI, RSVP, live updates, and the A/B bot run.
