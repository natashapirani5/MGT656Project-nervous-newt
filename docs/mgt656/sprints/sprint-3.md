# Sprint 3: collaborative itinerary

**Goal:** let a trip's group build the itinerary together (the organizer manages items,
participants propose changes, the organizer approves or rejects them), let invitees
respond with availability and an RSVP, and start the AI itinerary generator.

> TODO(team): update this report before merging if any PR below is merged before the
> Dec 2, 11:59pm ET deadline. Graders read `main` at the deadline.

## What shipped

As of Dec 1, no Sprint 3 story has been merged to `main` yet. The collaborative
itinerary is complete and in review: all three pull requests pass CI and are waiting for a
teammate's approval. They are stacked, so they merge in order: #45, then #46, then #47.

| Story | Pull request | Status (Dec 1) |
|---|---|---|
| [#26 Organizer adds, edits, and removes items](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/26) | [#45](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/45) | CI passing, awaiting review |
| [#27 Participants propose changes](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/27) | [#46](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/46) (stacked on #45) | CI passing, awaiting review |
| [#28 Organizer approves or rejects proposals](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/28) | [#47](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/47) (stacked on #46) | CI passing, awaiting review |

What these add, once merged ([#17 Collaborative itinerary](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/17)):

- **Organizer:** add, edit, and remove itinerary items from the trip page. Item dates must
  fall within the trip dates. Items the organizer adds are approved straight away.
- **Participants:** suggest a new item, a change to an item (showing old → new values), or
  removing an item (with a reason). Nothing changes until the organizer decides.
- **Organizer review:** "N suggestions waiting for your review", with Approve and Reject on
  each. Approval is refused if a suggestion now falls outside the trip dates, and an older
  suggestion can't undo a change that was already approved.
- **Permissions:** participants get the 403 page for organizer-only actions; people not on
  the trip get 404.

Also merged this sprint: TODO(team): link [#44 Sprint 2 report update](https://github.com/natashapirani5/MGT656Project-nervous-newt/pull/44) here if it
is merged (approved, CI passing).

## What works on staging and production now

- Staging: https://travel-planner-staging-9e6n.onrender.com
- Production: https://travel-planner-production-1ad2.onrender.com

Checked on Dec 1, 2026 (both sites run what was on `main` at the end of Sprint 2):

- [x] `/healthz` returns OK on both (the first request after idle takes about a minute on
  Render's free tier)
- [x] `/login/`, `/1ead64a`, and `/1ead64a/stats` load on both
- [x] Logged-in pages such as `/friends/` redirect to the login page when logged out
- [ ] TODO(team): both grader accounts log in on staging and production, and the friend
  directory, new trip, and invite flows still work
- [ ] TODO(team): if #45–#47 merge, check the itinerary on staging, then promote to
  production with **Manual Deploy** and check it there

## Working with agents

TODO(team): one concrete thing that worked or didn't when working with agents this sprint,
and what you changed as a result. (Team reflection, not drafted by the agent.)

## Backlog changes for Sprint 4

- **Moved to Sprint 4 (unfinished, not deleted):**
  - [#16 Respond to an invite: availability and RSVP](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/16): no pull request yet
  - [#20 Generate an itinerary with AI](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/20) and its sub-issues
    [#29 generate a draft](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/29), [#30 handle AI failures](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/30),
    [#31 daily usage limit](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/31): not started; nobody assigned yet
  - [#17 Collaborative itinerary](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/17) and [#26](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/26)–[#28](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/28),
    only if #45–#47 aren't merged by the deadline
- **Already planned for Sprint 4:** [#19 View a friend's travel profile](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/19),
  [#18 Dashboard: see what needs my attention](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/18),
  [#21 Live updates without page reloads](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/21),
  [#22 A/B test bot run readiness](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/22), and
  [#34 Sprint 4 report and submission](https://github.com/natashapirani5/MGT656Project-nervous-newt/issues/34)
- **Risk:** Sprint 4 now holds the AI feature (part of the required product and one of our
  three technical-challenge items), RSVP, and live updates, and it is due Fri Dec 11. The AI
  stories need owners right away.
