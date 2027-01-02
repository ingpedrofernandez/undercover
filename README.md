# UnderCover Agent: the Travel Insurance Platform

![An alien in disguise joins a line of travelers](assets/undercover.jpg)

UnderCover is a fictional travel insurer. This project is its claims platform: an AI agent works the queue of claims the way a claims handler would, and the handlers follow its work and stay in control on a dashboard.

## What it does

- **Decides claims.** For each claim, the agent reads the customer's story, documents, policy and claim history, and looks up the sections of the policy wording and claims manual it needs. It then approves, declines or refers the claim, works out the payout and explains why.
- **Works many at once.** A handler starts a dispatch, and up to 25 claim agents work the queue in parallel. A claim that is interrupted carries on from its last saved step.
- **Keeps people in control.** A payout over the approval limit, $1,000 to start with, is held until a senior handler signs it off. The backend enforces this, whatever the agent tries to do.
- **Measures itself.** Evaluations compare the agent's decisions with those of human handlers, for accuracy, quality of explanation, cost and time.
- **Improves with approval.** A second agent proposes changes to the claim agent's instructions, model or reasoning effort. A senior handler approves each one before it is tested, and it is kept only if the results are better.

All the customers, policies and claims are made up, and no real payments are made.

## How it's built

| Folder | What it holds |
|---|---|
| `backend/` | The API, the records and the business rules: FastAPI and SQLAlchemy, on Supabase Postgres |
| `agent/` | The claim agent, the dispatcher and the improver: LangGraph and LangChain, with models through OpenRouter and tracing in Langfuse |
| `dashboard/` | The handlers' dashboard: React, Vite and TypeScript, with Supabase Auth |
| `e2e/` | Playwright end-to-end tests |
| `data/` | The fictional business data |
| `docs/` | The spec, tech stack, plans and current status |

## Running it

You need [uv](https://docs.astral.sh/uv/), Node 26, a Supabase project with its handlers' sign-ins, and an OpenRouter key. Put these in a `.env` file at the root:

```
DATABASE_URL=
VITE_SUPABASE_URL=
VITE_SUPABASE_PUBLISHABLE_KEY=
OPENROUTER_API_KEY=
UNDERCOVER_API_KEY=
```

`UNDERCOVER_API_KEY` is a long random value of your own. `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` are optional, for tracing. Then:

```
uv sync
npm install
npm run seed
npm run dev
```

The dashboard opens at http://localhost:5173. `npm run seed` resets all the records, so run it only the first time or to start again.

`npm run check` runs every check and test. `npm run build` builds the dashboard, which the backend then serves itself.

See [docs/SPEC.md](docs/SPEC.md) for what the business asked for and [docs/STATUS.md](docs/STATUS.md) for what's built.
