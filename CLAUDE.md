# BuyWise project rules

`TECHNICAL_DESIGN.md` is the current plan. `BUYWISE_PROJECT_SPEC_CHATGPT.md` is older and loses where they differ. The assignment brief is `project requirements.jpg`.

## Deliverable
- The owner runs BuyWise on their own Windows laptop and shows the professor that it works. No report or slides are needed.
- One command must start the whole app. The README gives the setup steps and a short demo script with one good case and one handled failure.
- The assignment still asks for at least six test questions with results, so keep the recorded results in the repo, ready to show.

## Workflow
- Follow the PR order in section 13 of the design, one branch and one PR each.
- The owner allows Claude to merge a PR and move to the next one only when CI is green and Claude has verified that the work passes. Otherwise stop and report. PR 1 must add CI before it can be merged.
- The deadline is tight. Don't add features outside the design.

## Data
- Never invent specs, prices, sources or test results. Leave unverified values empty and list them for the owner to check.
- Use permitted access only. If a store blocks access, don't work around it.
- No claims that can't be proven, and no review opinions.

## Gemini
- The key is `GEMINI_API_KEY` in `.env` at the project root. Never print, log or commit it.
- The key is on the free tier. Keep live calls to a minimum and use recorded responses in tests and CI.

## Interface
- English only. Dark graphite with teal, no yellow, no white theme.
- Mockup: https://claude.ai/artifact/VmdxxunTDTCShyQcEjWi8j
