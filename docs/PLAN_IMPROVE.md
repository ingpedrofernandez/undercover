# Plan: an improver for the claim agent, and handlers who sign in

This plan builds the brief in `IMPROVE.md` on top of the swarm, in seven phases. Each phase leaves `npm run check` green and is committed before the next one starts. `docs/PROCESS.md` usually expects five or six phases. This one has seven because the improver's records, its agent and its page can each be proved on their own, and only the last phase spends money.

When it's done, handlers sign in with Supabase Auth, and the backend checks who they are on every action. The claim agent's instructions, model and reasoning effort are one configuration, kept in versions, and every dispatch and evaluation records the version it used. A judge grades each explanation against the handler's reason. On a new Improvement page, a senior handler starts a round: a second agent, the improver, reads the results, proposes a new version, waits for approval and asks for its evaluations. Code then keeps it or rolls it back on the held-out claims, and the improver proposes a better recipe for the next round. A Settings page holds the limits the improver can't touch, and the whole dashboard is brought up to the standard of enterprise software.

> **Sidenote from the brief:** For consistency with the course, please read `labs/week2day5.ipynb` and build the judge, the configuration's versions and the improver in the same style as the lab. Where the lab and this brief differ, follow the brief. Include this sidenote in your plan too.

## What was checked before writing this plan

These were tried rather than assumed. The library checks ran on stub models and a local stand-in, so they spent nothing.

| Question | Answer |
| --- | --- |
| Supabase's signing keys | One public key, `ES256`, at the JWKS address. Sign-ups are off |
| **OpenRouter's credit limit** | **$1.00 on the key, with $0.33 left. The live runs should cost about $0.40 to $0.60, so the limit must be raised before phase 7** (see that phase's first criterion) |
| Can a proposal outside the models allowed skip the handler? | Yes. `HumanInTheLoopMiddleware` takes a `when` predicate on each tool. With `when` false there is no interrupt, the tool runs and refuses, and the improver reads the refusal |
| Does a rejection's reason reach the improver? | Yes, as the tool message `User rejected the tool call for propose_change with reason: ...`, and the tool does not run |
| Does `parallel_tool_calls=False` reach the model? | Yes, through `request.override(model_settings=...)` in `wrap_model_call` |
| The judge's address | `server_url` takes the origin. The SDK adds `/api/alpha/decisions` |
| The judge's retries | `retries=None` makes exactly one request on a 500 |
| The judge's letter | `probabilities` is keyed `"0"` to `"3"`. A reply with a score of 1.4 (which rounds to C) and F most likely gives F |
| The judge's timeout | `timeout_ms` is httpx's timeout for each read, so it doesn't cap a slow, trickling reply. `asyncio.wait_for` around the call does |
| `.env` for the dashboard only | `node --env-file=.env` hands Vite the `VITE_` values from the process. `dashboard/` has no `.env`, so Vitest and the end-to-end server never read one, and `envDir` stays unset |

## Design

### Following the lab

| As in the lab | Different, and why |
| --- | --- |
| A configuration of instructions, model and reasoning effort, each change a new version | Versioned records in the backend, with who proposed and approved each one and when |
| `RUBRIC`, the three `JUDGE_QUESTIONS`, Jev's `score` as the grade, the most likely level as the letter | The state also holds the agent's recorded `section`, as the brief asks. The lab's `same_section` question reads `agent.rationale`, but our agent records its section separately, so the question reads `agent.section`. Otherwise a right section left out of the prose would count as a miss. **To confirm with the user** |
| `compare` and `keep_or_roll_back`, with cost and time as fractions of the old value and accuracy and grade as differences | The same logic in `backend/improvement_rule.py`, working to the round's saved settings. A version with no grade is rolled back |
| `OBJECTIVES`, `NOISE`, `TOLERANCE`, `BUDGET` and `ALLOWED_MODELS` | The same values, in the database and in `data/`. Prices are numbers |
| `read_results`, `propose_change`, `run_evaluation` and `propose_recipe` | The same names. They reach the backend through `agent/improver_api.py`. The backend, not the tool, records versions and verdicts |
| The wrong claims and the five right ones explained least well | The same, with the judge's two checks beside the grade |
| `create_agent` with `HumanInTheLoopMiddleware` and approve or reject | A `PostgresSaver`, `durability="sync"`, a new thread for each round, a `when` check on the models allowed, and a model call cap |
| GPT-6 Luna at medium through `ChatOpenAI` | Through `ChatDeepSeek`, as the claim agent, which keeps the reasoning OpenRouter sends |
| The improver's prompt says the claim agent doesn't see the manual or the history | Not true of our agent. Its instructions describe what our claim agent really works from |
| One Langfuse session for all the rounds | One session for each round, named `improvement-round-<id>:<thread id>`. The thread id keeps a reseeded round 1 out of the old round 1's session |

### How a round runs

```mermaid
stateDiagram-v2
    [*] --> first_evaluations: started, if the current version lacks scores
    [*] --> improving: started, if it has them
    first_evaluations --> improving
    improving --> waiting_for_change: a proposal within the models allowed
    improving --> finished: proposes nothing
    waiting_for_change --> improving: rejected, with the reason
    waiting_for_change --> evaluating: approved
    evaluating --> verdict: kept or rolled back
    verdict --> waiting_for_recipe: proposes a recipe
    verdict --> finished: proposes none
    waiting_for_recipe --> verdict: rejected, with the reason
    waiting_for_recipe --> finished: approved
    first_evaluations --> stopped
    improving --> stopped
    waiting_for_change --> stopped
    evaluating --> stopped
    verdict --> stopped
    waiting_for_recipe --> stopped
```

The page words these stages as the brief lists them, with "1, 2 or 3 of 3" counted from the round's evaluations.

An approval reaches the improver this way, and a rejection the same way:

```mermaid
sequenceDiagram
    participant D as Dashboard
    participant B as Backend
    participant S as Agent's service
    participant I as Improver
    D->>B: decide_proposal, with the access token
    B->>B: check the handler may approve
    B->>S: decide_proposal, with the handler
    S->>S: take the one-run lock, or refuse naming what is running
    S->>B: record_proposal_decision
    B-->>S: recorded, or refused if the round has stopped
    S-->>B: 202, or the refusal
    B-->>D: 202, or the refusal
    S->>I: resume in the background, holding the lock
```

### Who guarantees what

| Rule from the brief | Enforced by |
| --- | --- |
| Every handler action needs a valid sign-in | `backend/auth.py`: the token's signature against the project's public keys, the audience `authenticated`, an asymmetric algorithm only, and a handler with that email |
| Only a senior handler starts or stops a round, decides a proposal or changes a setting | The `SeniorHandler` dependency on those routes. The page says why as well |
| Nothing takes effect until a handler approves | A version or a recipe is only ever created by `record_proposal_decision`, from a proposal waiting for approval, with a handler who `can_approve_over_limit` |
| The improver can't change the objectives, noise, tolerance, limit, models, approval limit, sets or judge | It has four tools and none of them writes these. `agent/improver_api.py` has no function that does |
| A proposal outside the models allowed never reaches a handler | The `when` predicate skips the interrupt, the tool refuses, and the backend's `record_proposal` refuses it too |
| Only one round is open | `create_round` refuses while a round isn't finished or stopped |
| A round keeps its settings | `rounds.settings` is a copy made at the start, and everything in the round reads that copy |
| One dispatch, evaluation or stretch of improver work at a time | The service's lock. It remembers what holds it, so a refusal can name it. The improver's evaluations run inside its stretch and never take the lock |
| An approval refused while something runs records nothing | The lock is taken before anything is recorded |
| A version's scores count only the whole-set evaluations its rounds ran | `version_scores` selects finished runs with a `round_id`, that `version` and `tiny` false |
| The improver sees only scores from the held-out set | `backend/improver_view.py` reads labels and claims for `eval_set = "evaluation"` only, and a test searches its whole output for held-out ids and reasons |
| The claim agent can't reach the scores or the decisions | `agent/api.py` has no such function, `get_run_configuration` holds no scores, and only `improver.py` and `rounds.py` import `improver_api` |
| A stopped round leaves the current version as it was | A version becomes current only inside `record_verdict`, in one transaction, and that refuses a stopped round. A stop after the verdict changes nothing |
| No new claim starts once the limit is spent or the round has stopped | The dispatcher asks `may_start_claim` before each claim |
| No new model call after a stop | The backend tells the service, which sets a stop signal that the claim agents' `agent` node and the improver's middleware check |
| What was spent is always counted | Model calls already made are recorded even after a stop. "Refuses anything the round records" applies to its stage, proposals, evaluations and verdict, never to its costs |
| A round waiting for approval survives a restart | On startup, the service stops only rounds that were working. The waiting ones keep their checkpoint and carry on when decided |
| A new approval limit applies to later decisions | A held claim stays held by its status, and `decisions.approval_limit` keeps the limit it was decided under, so messages stay true |

### Records

| Table | Columns | Notes |
| --- | --- | --- |
| `handlers` | gains `email` (unique) | From `data/handlers.json` |
| `handler_decisions` | gains `reason`, `reference` | Read only by the judge and, for the evaluation set, the improver's view |
| `settings` | `setting_id`, `record` (JSON), `changed_by`, `changed_at` | Replaces the one-row table. One row per change, and the newest is in force |
| `configuration_versions` | `version`, `instructions`, `model`, `reasoning_effort`, `based_on`, `reason`, `proposed_by`, `approved_by`, `approved_at`, `round_id`, `status` (`kept`, `testing`, `rolled_back`, `stopped`) | The current version is the newest `kept` one, so there's no pointer to keep in step |
| `recipe_versions` | `version`, `recipe`, `based_on`, `reason`, `proposed_by`, `approved_by`, `approved_at`, `round_id` | The current recipe is the newest |
| `rounds` | `round_id`, `thread_id`, `stage`, `recipe_version`, `settings` (JSON), `base_version`, `tried_version`, `reason`, `scores_before`, `scores_after`, `verdict`, `why`, `started_by`, `started_at`, `stopped_by`, `finished_at` | `tried_version` is a foreign key. `configuration_versions.round_id` is a plain integer, so `drop_all` meets no cycle |
| `round_proposals` | `proposal_id`, `round_id`, `kind`, `record` (JSON), `reason`, `status`, `decided_by`, `decided_at`, `rejection`, `created_at` | Every proposal that reached a handler |
| `improver_calls` | `call_id`, `round_id`, `input_tokens`, `output_tokens`, `cost`, `created_at` | From OpenRouter's `usage.cost` |
| `claim_grades` | `run_id`, `claim_id`, `score`, `letter`, `same_grounds`, `same_section`, `cost` | Null score means not graded. The checks are probabilities |
| `runs` | gains `version`, `round_id`, `stopped_because` | `reasoning_effort` also takes `default`, `minimal` and `medium` |
| `decisions` | gains `approval_limit` | The limit in force when it was decided |

New files: `data/improvement.json` (objectives, noise, tolerance, spending limit and 25 agents at once), `data/models.json` (the three models in the lab, their efforts and numeric prices) and `backend/instructions/recipe.md` (the lab's first recipe).

### The rule, the scores and the spending

- **A version's scores** are the means of its counted runs on each set. A run's grade is the mean of its graded claims, or none if it has no graded claim. A version's grade is the mean of the runs that have one.
- **The verdict**, in this order: no grade, rolled back; below a floor, rolled back; any measure worse by more than its tolerance, rolled back; no measure better by more than its noise, rolled back; otherwise kept. If the *current* version has no grade, the grade is neither better nor worse.
- **An evaluation's estimate** is its claims times the highest cost per claim of any finished evaluation on that model. For a model with no such run, it is the current model's figure times the larger of the input and output price ratios. If the current model has no runs either, as in the first evaluations after a seed, the estimate is 0 and the limit is enforced claim by claim.
- **`run_evaluation` is checked once, for all 75 claims**, as in the lab. If it can't be afforded, the version is rolled back without a claim being run.
- **The limit can be passed slightly.** With 25 claim agents at once, a whole evaluation starts before any of it has been spent. So the estimate is what protects the round, `may_start_claim` stops what hasn't started, and the OpenRouter key's credit limit is the last backstop.
- **Failing to reach a verdict.** If the improver ends with an approved version it never evaluated, code rolls that version back. If the current version's first evaluations are cut short, the round finishes with no version tried.

### The judge

`backend/judge.py` is the only place that calls the endpoint and the only reader of its address (`JUDGE_URL`, by default `https://openrouter.ai`). It grades with `create_async`, each call inside `asyncio.wait_for(..., 10)`, with `retries=None`. A claim with no decision gets F, a score of 0 and both checks no, without a call. A call that fails or times out leaves the claim not graded. With `MODEL_NAME` set, no call is made and every claim is not graded.

`finish_run` must not hold a database connection while it waits for the judge, or four finishing requests would starve the claim agents. It becomes an `async` route in three steps: read the claims on a short connection, grade with none held, then write the grades and finish on a second short connection. A run that was cut short is marked stopped and isn't graded.

### The improver

**Parts.** `agent/improver.py` holds the improver's instructions, its four tools, its middleware and `create_agent`. `agent/improver_api.py` is its own client. `agent/rounds.py` runs a round from start to finish. `agent/stop.py` holds the one stop signal. The dependency goes one way: `api` <- `tools` <- `harness` <- `dispatcher` <- `work` <- `improver` <- `rounds` <- `service`.

**Middleware**, in order:

1. `RoundGuard`, in `wrap_model_call`: turns off parallel tool calls, ends the round's work if it has been stopped or has spent its limit, and records each reply's cost.
2. `HumanInTheLoopMiddleware` on `propose_change` and `propose_recipe`, with `when` on the change.
3. `ModelCallLimitMiddleware(thread_limit=30, exit_behavior="end")`, the claim agent's cap, across the whole round.

The round id and the models allowed reach the tools through `ImproverContext`, the framework's runtime context.

**Instructions** wrap the recipe and are written as goals (`docs/CODE_STANDARDS.md` rule 12): find a change that generalizes to claims it hasn't seen, within the objectives and the limit. They say what the claim agent works from, and that a change never names a claim. The recipe is data and may be a list of steps.

**`run_evaluation`** asks the backend whether the version may be evaluated, runs `work.evaluate` three times in a fresh `contextvars.Context`, then asks the backend for the verdict, which it hands back to the improver.

### API

Every operation keeps an `operation_id`, a one-line docstring and no optional inputs. The token travels as a bearer scheme, not an optional parameter.

**Handler actions** (\* a senior handler only):

| Operation | Route | What it does |
| --- | --- | --- |
| `get_signed_in_handler` | `GET /api/me` | The signed-in handler's name, role and what they may do |
| `start_dispatch` | `POST /api/dispatches/start` | Now needs a sign-in |
| `start_evaluation` | `POST /api/evaluations/start` | Now needs a sign-in |
| `sign_off_claim` | `POST /api/claims/{claim_id}/sign-off` | No body. Records the signed-in handler |
| `update_settings`\* | `PUT /api/settings` | Records a new row with who and when |
| `start_round`\* | `POST /api/rounds/start` | Asks the service, and writes nothing itself |
| `stop_round`\* | `POST /api/rounds/{round_id}/stop` | Marks it stopped, then tells the service |
| `decide_proposal`\* | `POST /api/rounds/{round_id}/proposals/{proposal_id}/decide` | `{decision, reason}`. Passes it to the service, with the handler, and passes on a refusal |

The brief's notes name `POST /api/dispatches` and `POST /api/evaluations` as the routes to protect. In our build those are the service's own `create_dispatch` and `create_evaluation`, which stay open. The handlers' routes are the `/start` ones above.

**Reads for the dashboard:** `get_settings`, `list_models`, `list_versions`, `get_version` (with its diff), `list_rounds`, `get_round`, `list_recipes` and `get_recipe` (with its diff).

**For the claim agent's side**, in `agent/api.py`: `get_current_configuration`, `get_run_configuration` and `may_start_claim`. None holds a score.

**For the improver**, in `agent/improver_api.py`: `create_round`, `get_round_brief` (its instructions and recipe), `get_improver_view`, `list_missing_evaluations`, `record_round_stage`, `record_improver_call`, `record_proposal`, `record_proposal_decision`, `begin_version_evaluations`, `record_verdict`, `finish_round` and `stop_working_rounds`.

**Changed or removed:** `create_dispatch` and `create_evaluation` take `version`, and the evaluation also `round_id`. `finish_run` grades. `stop_run` is new. `get_instructions` and `list_handlers` go.

**The agent's service** adds `start_round`, `decide_proposal` and `stop_round`.

### Modules

| Module | | Its one job | Imports |
| --- | --- | --- | --- |
| `backend/auth.py` | new | Check a token and find its handler | `jwt`, `database`, `models` |
| `backend/settings.py` | changed | Read the settings in force | `database`, `models` |
| `backend/settings_router.py` | new | The router for settings and the models allowed | `auth`, `settings` |
| `backend/configuration.py` | new | The router for versions and recipes | `database`, `models`, `diffs`, `version_scores` |
| `backend/diffs.py` | new | Line diffs with `difflib` | `difflib` |
| `backend/version_scores.py` | new | A version's scores from its counted runs | `database`, `models`, `scoring` |
| `backend/judge.py` | new | The one call to Jev, and grading a run's claims | `openrouter`, `models` |
| `backend/improvement_rule.py` | new | Compare scores and keep or roll back, as plain functions | `models` |
| `backend/spending.py` | new | What a round has spent, and an evaluation's estimate | `database`, `models` |
| `backend/improver_view.py` | new | What the improver may read | `database`, `models`, `version_scores`, `spending` |
| `backend/rounds.py` | new | The router for rounds and their proposals | `auth`, `database`, `models`, `improvement_rule`, `spending`, `improver_view`, `agent_service` |
| `backend/database.py`, `models.py`, `seed.py`, `main.py` | changed | The tables, shapes, seeding and routers above | |
| `backend/claims.py`, `runs.py`, `run_records.py`, `evaluations.py`, `scoring.py`, `documents.py`, `records.py` | changed | The signed-in handler, versions, grades and limit | |
| `backend/agent_service.py` | changed | Also starts, decides and stops rounds | `httpx`, `fastapi` |
| `agent/stop.py` | new | The signal that the round at work has been stopped | `threading` |
| `agent/improver_api.py` | new | Every call the improver's side makes to the backend | `httpx` |
| `agent/improver.py` | new | The improver: instructions, tools, middleware and agent | `improver_api`, `harness`, `work`, `stop`, LangChain |
| `agent/rounds.py` | new | A round from start to finish, and resuming after a decision | `improver`, `improver_api`, `work` |
| `agent/api.py`, `harness.py`, `dispatcher.py`, `work.py`, `service.py` | changed | Build from a version, check the stop and the gate, name what's running | |
| `dashboard/src/auth.ts` | new | The one Supabase client | `@supabase/supabase-js` |
| `dashboard/src/session.tsx` | new | Who is signed in, for every page | `auth`, `api` |
| `dashboard/src/theme.ts` | new | Light, dark or system, remembered by the browser | |
| `dashboard/src/components/` | new | `PageHeader`, `ConfirmDialog`, `DiffView`, `StateChip`, `StatePanel` (loading, empty, error), `ScoresChart`, `RoundProgress`, `ProposalPanel` | |
| `dashboard/src/pages/` | new | `SignInPage`, `ConfigurationPage` (replaces `InstructionsPage`), `SettingsPage`, `ImprovementPage` | |
| `e2e/auth-stand-in.ts`, `e2e/judge-stand-in.ts`, `e2e/auth.setup.ts` | new | Stand-ins for Supabase Auth and the judge, and a saved sign-in | |

### Fixing the code before building on it

1. **A failed run stays `running`.** The brief's notes say a dispatcher that fails marks its run stopped. Ours doesn't: `work.evaluate` and `work.dispatch` have no such path, so the run stays `running` until the next restart. A round depends on this, so it's fixed first, in phase 2.
2. **`reasoning_effort` `none`** means "no setting" in `harness.model_settings`, but it's a real level on Luna. It becomes `default` for no setting (phase 2).
3. **The harness reads one global model and instructions.** `model()` and `claim_graph` take the run's version, and the dispatcher's `Send` carries it, as in the lab (phase 2).
4. **A request holds its connection for its whole life.** A handler action that calls the service, which calls back to the backend, could wait on its own slot, and on SQLite could hit a lock. `database.py` gains one helper for a short connection, used by `auth.py` and `finish_run` (phases 1 and 3).
5. **`list_evaluations` runs one query per evaluation** every two seconds, and rounds add nine or more evaluations. It moves to one query for all of them (phase 3).
6. **`test_the_agent_cant_read_the_scoreboard` doesn't exist in our build,** though the brief's notes refer to it. Phase 2 adds it.
7. **Rule numbers.** The brief cites `docs/CODE_STANDARDS.md` rules 7, 13 and 14, but ours stops at 13. By their content they are our rule 8 (one client), rule 10 (the parts of the agent) and rule 12 (instructions as goals), and those are the ones this plan updates. **To confirm with the user.**

### Dashboard

- **Shell.** A header with the brand, navigation showing where you are (Queue, Scoreboard, Improvement, Configuration, Settings), the signed-in handler with their role, and Sign out. Every page opens with the same `PageHeader`: a title, a line on what the page is for and its main action.
- **Sign-in** (`/sign-in`). Email and password, a plain error, no sign-up, and back to the page you asked for.
- **Configuration** (`/configuration`). The current version's instructions, model and effort, then every version with its state and held-out scores. Selecting one shows who proposed and approved it, why, and its diff from the version it was based on.
- **Improvement** (`/improvement`). Start or stop a round, and a progress strip through the stages. A proposal panel shows the reason, model and effort before and after, and the diff, with Approve and Reject (a reason is required). Then a chart, the rounds newest first, and the recipe's versions. Someone who isn't senior sees all of it, with a note saying what they can't do and why.
- **The chart** is SVG with no new library: held-out accuracy and grade for each version tried, in two stacked panels sharing the version axis, because the two scales differ. Kept and rolled-back versions are marked by shape as well as color.
- **Settings** (`/settings`). The groups in the brief, with units, a saved-by line, the models allowed read-only, and the appearance switch.
- **Scoreboard and evaluation pages** gain the average grade and each claim's grade with its two checks. "Not graded" is shown in words.
- **The standard (point 8).** Numbers right-aligned in tabular figures with units. A status is always a color and a word. Loading, empty and error states say what to do next. `ConfirmDialog` (a native `<dialog>`) comes before anything that changes the agent or a setting. Refreshes keep the old data on screen and reserve their space. `styles.css` takes its colors from `data-theme` as well as the system setting, set before first paint. The red edge on a missed row breaks `docs/BRAND.md`'s rule on one-edge borders and is replaced.

### Connections at once

The limits don't change: 4 for the backend and 4 for the agent's service, which the improver's checkpointer shares. Grading holds none while waiting for the judge.

### Docs

`docs/SPEC.md` gains the sign-in, the improver, the approval limit as a setting and what the team needs to see, and loses "No sign-in". Its rule that the agent never sees the handlers' decisions gains the one exception: the improver reads them on the evaluation set. `docs/TECH_STACK.md`, `docs/PROCESS.md`, `docs/STATUS.md` and `data/README.md` describe the product as it now is. `docs/CODE_STANDARDS.md` rule 8 names the improver's client and the dashboard's Supabase client, and rule 10 names the six parts of the agent.

### How the criteria are checked

Tests run on SQLite with an in-memory checkpointer, a stub model, a stub judge and tokens signed by a test key. Nothing reads `.env`. Against `npm run dev`, phases 1 to 6 call no model: API calls with `curl`, pages through the Playwright MCP server, and Supabase through its MCP server. The only live runs with the real model are in phase 7, after one reseed.

## Phase 1: Handlers sign in

Sign-in comes first so that every later page is built signed in. Add `pyjwt[crypto]` and `@supabase/supabase-js`. Seed each handler's email, and set `can_approve_over_limit` to `false` for Marcus Oyelaran and Priya Raman. Build `backend/auth.py`, protect the three existing actions, and make a sign-off record the signed-in handler. Build the sign-in page, the session and the header. Add the Auth stand-in, and have every end-to-end spec start signed in.

- [x] `uv run python -c "import jwt; print(jwt.__version__)"` works, and `pyproject.toml` lists `pyjwt[crypto]`. `package.json` lists `@supabase/supabase-js`
- [x] pytest: seeding stores each handler's email. Only Dana Whitfield has `can_approve_over_limit`
- [x] pytest: `get_signed_in_handler` returns the handler for a valid token
- [x] pytest: `start_dispatch`, `start_evaluation` and `sign_off_claim` each return 401 with no token, an expired token, the wrong audience, another key's signature, an `HS256` token or `alg: none`, and 403 for a valid token whose email is no handler's. None records anything or calls the service
- [x] pytest: a sign-off records the signed-in handler, with no `handler_id` in the request
- [x] pytest: a sign-off over the limit by Marcus Oyelaran returns 403 naming the handler and the limit, and the claim stays held
- [x] pytest: the service's own writes (`create_dispatch`, `create_evaluation` and everything under `/api/runs`) work with no token
- [x] pytest: while the backend calls the agent's service for a handler action, all four connection slots are free
- [x] `grep -rn "VITE_SUPABASE_URL" backend --include=*.py` finds it only in `backend/auth.py` and the tests, and `grep -rln "supabase" dashboard/src` finds only `auth.ts` and its test
- [x] vitest: signed out, every route shows the sign-in page and returns to the route after signing in. A wrong password shows a plain error. The header shows the handler's name and role, and Sign out returns to the sign-in page
- [x] vitest: `api.ts` sends the access token on every `POST`. A 401 ends the session and says to sign in again
- [x] vitest: the sign-off form has no handler list. For a handler who can't sign off, it says why and has no button
- [x] e2e: the Auth stand-in signs tokens with its own key, serves its public keys and answers the browser's cross-origin checks. The setup signs in through the page and every spec reuses the session. The existing specs pass
- [x] `npm run dev` on Windows starts all three processes. In the browser the dashboard reaches the real Supabase project, and `.env` is read only by `dev:dashboard`, through `node --env-file=.env`
- [x] Browser, against the real Supabase Auth: Dana Whitfield signs in with `HANDLER_PASSWORD`, the header shows that name, a reload keeps the session, Sign out works, and a wrong password is refused. The console shows no errors apart from the refused request
- [x] With a real token, `curl` to `/api/me` returns Dana Whitfield. With none, a handler action returns 401
- [x] With `.env` moved out of the way, `npm run check` passes

## Phase 2: The configuration's versions and the Settings page

Seed version 1 of the configuration and the recipe, and the settings. Fix the failed-run path and the `default` effort. The agent's service builds each run's claim agents from the run's version. Build the Configuration and Settings pages. The approval limit now comes from the settings.

- [x] pytest: seeding makes version 1 from `backend/instructions/claim.md` with `openai/gpt-6-luna` at `low`, recipe version 1 from `recipe.md`, the settings from `data/company.json` and `data/improvement.json` (the lab's values, 25 agents at once), and no rounds. Seeding again returns everything to version 1
- [x] pytest: `data/models.json` loads with numeric prices, and `list_models` returns them. With `MODEL_NAME` set, that model is the only one, at `default`, with a price of 0
- [x] pytest: a dispatch and a Scoreboard evaluation each record the current version, its model and its effort
- [x] Stub model test: the claim agents of a run use the instructions, model and effort of the run's version, and an older version can be run while another is current
- [x] pytest: `harness.model` passes Luna's `none` through as a real level, and `default` as no setting
- [x] pytest: `test_the_agent_cant_read_the_scoreboard` checks that `agent/api.py` has no function for evaluations, scores, handler decisions or starting runs, and that `get_current_configuration` and `get_run_configuration` hold no score
- [x] Stub model test: a dispatch or evaluation whose work raises is marked stopped, and the one-run lock is released
- [x] pytest: `update_settings` by Dana Whitfield records who and when. By Marcus Oyelaran it returns 403 and records nothing, and with no token 401. Negative or out-of-range values return 422
- [x] pytest: with the limit raised from $1,000 to $2,000, a new $1,500 approval is not held, a claim already held stays held, and its refusal still names $1,000
- [x] pytest: `diffs.py` on hand-worked texts gives the right added, removed and unchanged lines
- [x] vitest: the Configuration page shows the current version, every version and a selected version's diff, and has no control that edits it
- [x] vitest: the Settings page shows every setting with its unit and the models read-only. A senior handler saves through the confirmation dialog. Anyone else sees the values and why they can't change them
- [x] e2e: a senior handler changes a setting through the dialog and the new value and who changed it show after a reload
- [x] e2e: the header has Queue, Scoreboard, Improvement, Configuration and Settings, and the Instructions link is gone
- [x] `grep -rn "get_instructions\|listHandlers\|InstructionsPage" agent backend dashboard/src e2e` finds nothing
- [x] `npm run seed` works, and through the Supabase MCP server `undercover.configuration_versions` and `recipe_versions` each hold version 1
- [x] `npm run check` passes

## Phase 3: The judge

Seed the handlers' reasons and references. Build `backend/judge.py`, and grade an evaluation's claims as part of finishing it, with no connection held while it waits. Show the grades on the Scoreboard and the evaluation page. Add the judge's stand-in.

- [x] pytest: seeding stores a reason and a reference for all 50 handler decisions
- [x] `grep -rln "handler_decisions" agent` finds nothing, and `grep -rn "alpha.decisions\|JUDGE_URL" backend --include=*.py` finds them only in `backend/judge.py` and the tests
- [x] pytest, on a stub judge: the state holds the handler's decision, reason and reference beside the agent's decision, reason and section, and the three questions are sent with `retries=None`, the 10-second limit and `server_url` from the environment
- [x] pytest: the score is Jev's `score`, and the letter is the most likely level, including a case where rounding the score would give another letter
- [x] pytest: the checks are stored as probabilities and show as yes or no
- [x] pytest: an undecided claim gets F with a score of 0 and no call to the judge
- [x] pytest: a claim whose call fails or times out shows as not graded and is left out of the average, and a run with no graded claims has no grade
- [x] pytest: with `MODEL_NAME` set, the judge isn't called and every claim is not graded
- [x] pytest: with a stub judge that never answers, `finish_run` on 25 claims returns in under 20 seconds, and no connection slot is held while it waits
- [x] pytest: the judge's cost is recorded with the evaluation and is not in `cost_per_claim`
- [x] pytest: `get_evaluation` holds no handler's reason or reference for either set
- [x] pytest: `list_evaluations` makes the same number of queries for one evaluation as for ten
- [x] vitest: the Scoreboard shows the average grade, and an evaluation's page shows each claim's letter, score and two checks, with "Not graded" where there is none
- [x] e2e: an evaluation played out through the API is graded by the judge's stand-in, and its grades show on both pages
- [x] `npm run check` passes

## Phase 4: Rounds in the backend

Build everything about a round that needs no model: its records and stages, the rule, the spending, the improver's view and the proposals. Keeping this apart means the business rules are proved by hand-worked tests before an agent is involved.

- [x] pytest, by hand: a version kept on accuracy, one kept on cost, one rolled back for missing a floor, one for a measure worse than its tolerance, one for nothing better than its noise, and one with no grade. Cost and time are compared as fractions of the old value, accuracy and grade as differences, including values exactly on each boundary
- [x] pytest: a version's scores count only finished whole-set evaluations its rounds ran, leaving out Scoreboard runs, tiny runs and stopped runs
- [x] pytest: `list_missing_evaluations` returns one evaluation-set run and two held-out runs for a new version, only what's left after a partial start, and nothing once it has all three
- [x] pytest: the improver's view holds the current version, its scores on both sets, the wrong claims and the five right ones with the lowest grades, each with the handler's and agent's decisions and reasons and the judge's grade and two checks. It also holds the earlier rounds, the objectives, noise, tolerance, rule, what's left of the limit and the models allowed
- [x] pytest: the improver's view contains no held-out claim id, reason, reference or decision anywhere in its JSON, but does contain the held-out scores
- [x] pytest: `create_round` copies the settings, and a later settings change doesn't reach the round's rule, limit or agents. A second open round is refused
- [x] pytest: a recorded proposal changes no version or recipe until it is approved. A proposal outside the models allowed is refused
- [x] pytest: `record_proposal_decision` creates the version or recipe with who and when. A rejection records its reason. Deciding twice, or a stale proposal, returns 409
- [x] pytest: `start_round`, `stop_round` and `decide_proposal` return 401 with no token and 403 for Marcus Oyelaran, with nothing recorded and the service not called
- [x] pytest: `begin_version_evaluations` refuses an evaluation estimated over what's left and records the version as rolled back, with the reason. The estimate is worked out by hand, including a model with no runs scaled by the larger price ratio
- [x] pytest: what a round has spent is its improver's calls, all its evaluations' model calls and their judge calls
- [x] pytest: `may_start_claim` is false once the limit is spent or the round has stopped, and true for a run outside a round
- [x] pytest: an evaluation cut short by the limit finishes as stopped, says why and isn't graded, and its version is rolled back
- [x] pytest: a stopped round refuses every further stage, proposal, evaluation and verdict, but still records a model call already made. Stopped before its verdict, the current version is unchanged. Stopped after it, the kept version stays current
- [x] pytest: `stop_working_rounds` stops rounds that were working and leaves those waiting for a handler
- [x] The OpenAPI test passes with every new operation
- [x] `npm run check` passes

## Phase 5: The improver

Build the improver as a sixth part of the agent, on a stub model. The service starts, resumes and stops rounds, holding the one-run lock for each stretch of work.

- [ ] pytest: the improver's tools are exactly `read_results`, `propose_change`, `run_evaluation` and `propose_recipe`
- [ ] pytest: only `agent/improver.py` and `agent/rounds.py` import `improver_api`, and `agent/tools.py`, `harness.py` and `dispatcher.py` import neither it nor the improver
- [ ] pytest: the improver's model is GPT-6 Luna at `medium` with `parallel_tool_calls=False`, or `MODEL_NAME` at `default`
- [ ] pytest: its instructions wrap the recipe, say what the claim agent works from, and say a change never names a claim
- [ ] Stub model test: a whole round: first evaluations, a proposal that waits, an approval, three evaluations in a fresh context, a verdict, a recipe that waits, an approval, finished. Its records show each stage, the recipe, the settings, the version, the scores, the verdict, who decided and the cost
- [ ] Stub model test: the current version already has its scores, so the round runs no first evaluations
- [ ] Stub model test: a rejection's reason reaches the improver, which proposes again
- [ ] Stub model test: a proposal outside the models allowed goes back to the improver with no interrupt and nothing recorded, and it then proposes one within them
- [ ] Stub model test: an improver that proposes nothing finishes with no version tried
- [ ] Stub model test: an improver that ends after an approval without evaluating has that version rolled back
- [ ] Stub model test: an approval while a dispatch runs is refused, naming the dispatch, with nothing recorded and the improver still waiting
- [ ] Service test: a dispatch or evaluation can run while a round waits for a handler. A start while a stretch runs is refused, naming the round
- [ ] Stub model test: the improver's evaluations run within its own stretch and are never refused because of it
- [ ] Stub model test: a stop during an evaluation starts no more claims or model calls, the evaluation shows as stopped, the current version is unchanged, and the lock is released when the work in hand ends
- [ ] Stub model test: a round waiting for approval survives a restart of the service and carries on from its checkpoint when approved. A round that was working is stopped by the restart
- [ ] Stub model test: an evaluation refused for its estimate rolls the version back without running a claim
- [ ] Stub model test: each round uses a new thread id, and the evaluations inside a round save nothing into the improver's thread
- [ ] Tracing test: the improver's work is in one session named after the round and its thread, and each claim of its evaluations is tagged with its run and its round
- [ ] `npm run check` passes

## Phase 6: The Improvement page

Build the page a handler runs the loop from, with the diff view, the chart and the confirmation dialogs.

- [ ] vitest: a senior handler starts a round through the dialog, and a refusal names what is running
- [ ] vitest: the progress strip shows each stage in words, with "1, 2 or 3 of 3" for both sets of evaluations
- [ ] vitest: a waiting change shows its reason, the diff with additions and removals in color and marked by more than color, and the model and effort before and after. A waiting recipe uses the same diff view
- [ ] vitest: approving asks for confirmation. Rejecting requires a reason. A refusal is shown and the proposal stays
- [ ] vitest: the rounds are newest first, with the recipe version, version tried, scores before and after, verdict and why, who decided what and when, and the cost. A round with no version tried and a stopped round each read correctly
- [ ] vitest: the chart draws each version tried, marks kept and rolled back, handles a version with no grade, and has a text alternative
- [ ] vitest: someone who isn't senior sees the round and proposal with a note saying what they can't do and why, and no action buttons
- [ ] vitest: the page has clear loading, empty and error states, and a refresh doesn't remount or move the content
- [ ] e2e: signed in as Dana Whitfield, the handler starts a round, and the stand-in for the agent's service is asked with that handler's name
- [ ] e2e: a proposal played out through the API shows on the page. The handler approves it, the stand-in is asked with the decision and the handler, and the test plays out the rest through the API: the evaluations, the verdict and the finished round
- [ ] e2e: signed in as Marcus Oyelaran, the same page has no action buttons, and the API refuses each action
- [ ] e2e: the theme switch changes the colors and is remembered after a reload
- [ ] Browser: the page in light and dark mode at 1366 by 768 has no horizontal page scroll and no console errors
- [ ] `npm run check` passes

## Phase 7: The look of the dashboard, the docs and the live runs

Bring the existing pages up to the same standard with small changes that alter nothing about how they work. Update the docs. Then run the live checks, with one reseed first and only the runs below.

**Before any live run:**

- [ ] The OpenRouter key has at least $1.00 left (`GET /api/v1/key`). **It has $0.33 today, so the student needs to raise its limit**
- [ ] `.env` sets no `MODEL_NAME` (checked by its key only). After each server logs "Application startup complete", `Get-NetTCPConnection -State Listen` shows that ports 8000 and 8002 are held only by the processes this `npm run dev` started

**The look:**

- [ ] Every page has the same header and spacing, navigation shows where you are, tables line up with numbers right-aligned and with units, and buttons look alike
- [ ] `grep` of `styles.css` finds no one-edge border or gradient fill
- [ ] The existing vitest and e2e tests pass with no change to what they assert about how pages work, beyond the sign-in and sign-off the brief changes

**The live runs,** after one `npm run seed`, with `npm run dev` and GPT-6 Luna, through the Playwright MCP server:

- [ ] Live: signed in as Dana Whitfield, round 1 starts on the Improvement page and shows its first evaluations 1, 2 and 3 of 3
- [ ] Live: the first proposal is rejected with a reason, and the improver's next proposal answers it
- [ ] Live: the next proposal is approved, its evaluations show 1, 2 and 3 of 3, then the verdict. The recipe is approved and the round finishes
- [ ] Live: round 2 runs the same way, approving each proposal
- [ ] Live: the rounds show the scores before and after, the verdict and the cost, and the Configuration page shows the versions and their diffs
- [ ] Live: through Langfuse's API, each round's improver traces are in one session
- [ ] Report: how far version 1's two held-out runs differed on each measure, beside the noise and the tolerance
- [ ] Live: a dispatch at N=25 on the current version records that version
- [ ] Live: signed in as Marcus Oyelaran, a payout waiting for sign-off can't be signed off and the settings can't be changed, on the page and through the API
- [ ] Live: signed in as Dana Whitfield, the same payout is signed off and paid
- [ ] Screenshots of every page in light and dark mode. A fresh subagent reviews them once, as a senior product designer would, against `docs/BRAND.md` and point 8 of the brief, and what it finds is fixed
- [ ] Report: what the live checks spent, from the backend's records and OpenRouter. On GPT-6 Luna it should be under $1

**The docs and the last check:**

- [ ] `docs/SPEC.md`, `docs/TECH_STACK.md`, `docs/PROCESS.md`, `docs/CODE_STANDARDS.md`, `docs/STATUS.md` and `data/README.md` describe the product as it now is, including these live runs
- [ ] With `.env` moved out of the way, `npm run check` passes

## To confirm with the user

1. The judge's `same_section` question reads the agent's recorded section instead of its prose, a small change from the lab.
2. The brief's rule numbers 7, 13 and 14 are taken to mean our rules 8, 10 and 12.

## Not in this plan

- An API key on the agent's calls to the backend. Until Week 3, the backend's reads and the service's own writes stay open, as the brief says, including the route that records a handler's decision on a proposal.
- Running rounds on free models. Students on `MODEL_NAME` build and test everything but don't run rounds.
- Editing a version or a recipe by hand, or making an older version current again.
- Changing the claim agent's graph, its tools, the policy wording or the claims manual.
- Cancelling a dispatch or a Scoreboard evaluation.
- Evaluations of `data/evals/harder` or `data/evals/even_harder`.
- Clearing old rounds' checkpoints.
- Deploying to the cloud.
