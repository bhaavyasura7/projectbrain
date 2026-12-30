# ProjectBrain

The Next.js workspace uses the live ProjectBrain API. New accounts start with an empty project list. Test data stays in the test suite. Standups default to local extraction. Owners can preview selected lines and authorize one budgeted Sarvam analysis at a time. See [standup review and delegation](docs/BACKEND.md#standup-analysis-and-review). See [Backend startup and milestone status](docs/BACKEND.md) for setup and limitations.


See [backend setup and verification](docs/BACKEND.md) and [browser captions and offline transcription](apps/meeting-capture/README.md).

## Run locally

Start Docker, then run these commands from the project root with Node 24 or 26 and npm available. Skip npm ci if the dependencies are already installed.

```sh
bash scripts/start-local.sh
cd apps/web
npm ci
npm run dev
```

Open [ProjectBrain](http://localhost:3000/workspace). Use Open workspace if the local profile is enabled. Otherwise use your existing account or create one from the project root with `docker compose exec api python -m projectbrain.accounts`.

## First project

1. Create a project and invite teammates. Review their skills and availability in Team capacity.
2. Define the requirements and add tasks. Enter start dates, deadlines and estimates for scheduling.
3. In Standups, add a consented transcript or check-in and queue extraction. Today links to statements awaiting review.
4. Check the speaker, evidence and deadline before proposing a task assignment. The lead approves and the assignee accepts.
5. Connect your GitHub repository for delivery evidence. Link QA results and checklist confirmations to the same revision.

The browser uses `/api` by default. If the backend is unavailable, the app reports the failure. Project data comes from the authenticated API. No browser role switcher or standalone HTML build is provided.

## Verify the web client

Run from `apps/web`.

```sh
npm run check
npm test
npm run contracts
npm run build
```

## Handoff

- docs/INTEGRATION.md explains service replacement, ownership, auth and error handling.
- docs/COVERAGE.md maps scope, limitations, decisions and outstanding verification.
- docs/test-results.txt and docs/build.txt capture local runs. They do not certify full-system acceptance.
- apps/web/app holds the routes, design tokens and responsive styling. components/ui.tsx holds shared controls. features groups workflows. services separates DTOs, selectors and network transport.
- public/horizon.svg is original vector artwork. The supplied screenshots informed spacing, contrast, restrained gradients and inset glass surfaces. No Sarvam assets or fonts are bundled.

## Icons

The interface uses inline SVGs from apps/web/components/icons.tsx. The landing cards use feature-art.tsx with light and dark palettes in app/landing.css. Both sets are original. The brand symbol is unchanged. No remote icon assets are required.

