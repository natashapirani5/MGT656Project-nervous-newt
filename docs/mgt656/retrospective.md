# Retrospective

<!-- Facts drafted by Claude Code from our sprint reports, issues, PRs, and git history;
the last bullet in each section is the team's own words. Review, trim to about half a
page, and delete this comment before merging. -->

## What went well

- **Getting organized early.** In Sprint 1 we stopped vibe coding the skeleton and set up
  issues with acceptance criteria, one branch per issue, and a shared agent-readme so
  everyone's agent worked from the same context. Every feature after that went through a
  pull request.
- **Safe delivery.** CI (tests, ruff, migrations check, seed twice on Postgres) became a
  required check on `main`, staging auto-deploys on merge, and production changes only
  with a Manual Deploy.
- **Splitting big stories.** The collaborative itinerary shipped as three stacked PRs
  (#45, #46, #47), one per sub-issue, which made each one small enough to review.
- **Finishing the scope.** All six core features shipped, plus three technical-challenge
  items: structured AI output with a daily limit (#48), CI/CD (#39), and live updates with
  htmx (#57).
- **Building it without a technical background.** Most of us didn't have a technical
  background, yet we completed every sprint, with Claude helping us navigate Render,
  GitHub, Neon, and the rest.

## What we would do differently

- **Watch deploys, not just merges.** Staging auto-deploy broke on Nov 12 and nobody
  noticed until Nov 18 (#40). In Sprint 3, RSVP (#49) was merged but not promoted to
  production until Sprint 4.
- **Don't let required work pile up at the end.** The first AI PR (#48) was closed
  unmerged on Dec 2, so Sprint 4 held the AI feature, the dashboard, live updates, and the
  A/B bot run. Live updates (#21) and bot readiness (#22) slipped past Sprint 4.
- **Never put passwords in the repo, even fake ones.** The seed command had default grader
  passwords in code, and on Dec 18 someone reported that they still worked on production.
  We rotated them and now set them only as Render env vars.
- **Plan the A/B reset date up front.** We weren't sure when the bot would run, so we never
  reset production's test visits (#22).
- **Align first, then divide the work.** We'd start with a meeting to make sure every
  member understood the project and the tools available before diving in and splitting
  up the work.

## How our way of working with AI agents changed

- **Sprint 1:** from vibe coding one big skeleton to giving every agent the same spec
  (agent-readme / CLAUDE.md) and one issue at a time.
- **Sprint 2:** agents did best when given the full project context; we also used them to
  diagnose errors.
- **Sprint 3:** we started using an agent to check the sprint against its goals before
  writing the report. It flagged failing tests, unmerged branches, and that #49 still
  needed a production deploy.
- **Sprint 4 and final:** agents built whole stories end to end (AI itinerary, dashboard,
  live updates), and we used them for final checks against the course requirements.
- **Overall:** the agents were a great help. They let us build something we would never
  have been able to without sitting in office hours for days.
