# Process

`uv sync` and `npm install` at the repo root install everything, including a git pre-commit hook. `npm run dev` starts the backend on port 8000 and the agent's service on port 8002, both with `.env` so their records and checkpoints are in Supabase, and the dashboard on http://localhost:5173, which reads the `VITE_` values from `.env` through `node --env-file`. `npm run seed` rebuilds the backend's records in Supabase from `data/`, empties the scoreboard and the rounds, takes the configuration and the recipe back to version 1 and leaves the checkpoints. It reads the held-out claims and the handlers' decisions from `data/evals/` into tables of their own, which no claim operation reads. A signed-in handler starts dispatches on the queue page, evaluations on the Scoreboard and rounds of the improver on the Improvement page; `uv run -m agent CLM-1001` works one claim. The tests never read `.env`: they run on SQLite and keep checkpoints in memory, and the end-to-end tests use stand-ins for the agent's service, Supabase Auth and the judge.

`npm run check` runs every check:

- Python: ruff (lint and format), pyright, and pytest with 80% coverage
- TypeScript: ESLint, Prettier, tsc, and vitest with 80% coverage
- Playwright end-to-end tests

The pre-commit hook runs the format, lint, type and unit test checks on every commit.

## Planning

When asked to plan, as in "Please plan the pilot", write the plan to `docs/PLAN.md` and write no code.

- Split the work into phases, usually 5 or 6, each building on the last.
- In the design, name each module the work adds or changes, its one job and what it imports, and check them against `docs/CODE_STANDARDS.md`. Where the existing code falls short of the standards, plan to fix it before building on it.
- Give each phase detailed success criteria that you can verify yourself: tests that pass, commands and their output, API calls and their responses, and pages you check in the browser with the Playwright MCP server. Write each one as a checkbox.
- Then stop and wait until you are asked to implement the plan.

## Implementing

When asked to implement the plan, as in "Please implement the plan for the pilot", build every phase in order without stopping. For each phase:

1. Build it, with tests.
2. Check every success criterion and fix whatever fails.
3. Review the phase's diff as a reviewer would, against every point in `docs/CODE_STANDARDS.md`, and fix what falls short. Green checks are not a review. At least:
   - `grep` for API paths and base URLs outside the API clients, and find none
   - each module still has one job, and no module reaches into another
   - there is one way to do each thing, such as calling the backend
   - agent instructions state a goal, not a script
4. Tick off its criteria in `docs/PLAN.md` and update `docs/STATUS.md`.
5. Commit. The pre-commit hook runs the checks; if it fails, fix the problem and commit again.

When the last phase is done, run `npm run check` and report the results.

## Rules

- Add tests with each change. Tests never call a model, the judge or Supabase Auth; use stubs and stand-ins.
- Outside a plan, commit each change once you have checked it and reviewed it against `docs/CODE_STANDARDS.md`.
- Run `npm run check` before you hand work over.
- Never use `git commit --no-verify`.
- Never lower a threshold, turn off a rule or exclude a file to get a green run. If a rule looks wrong, stop and ask.
- Keep `docs/STATUS.md` up to date.
- Never push.
- Don't open `data/evals/` unless you're asked to.
- A live run with the real model reseeds once first and keeps to the runs its plan names. Dispatches and evaluations replace the five-claim cap of earlier plans.
- Everything must work on Windows: write `package.json` scripts as `uv run` commands or `.mjs` files.
