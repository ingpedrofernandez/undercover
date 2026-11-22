import { defineConfig } from "@playwright/test";

// The tests run their own backend and dashboard, on their own ports and
// database, so they never touch the servers started by `npm run dev`. The
// backend tells a stand-in for the agent's service about each sign-off, and
// handlers sign in through a stand-in for Supabase Auth.
const AUTH_STAND_IN = "http://127.0.0.1:8004";

export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  use: { baseURL: "http://localhost:5174" },
  projects: [
    { name: "sign-in", testMatch: /auth\.setup\.ts/ },
    {
      name: "pages",
      dependencies: ["sign-in"],
      use: { storageState: "e2e/.auth/handler.json" },
    },
  ],
  webServer: [
    {
      command:
        "uv run -m backend.seed && uv run -m uvicorn backend.main:app --port 8001",
      url: "http://127.0.0.1:8001/api/health",
      env: {
        UNDERCOVER_DB: "e2e/undercover.db",
        UNDERCOVER_AGENT: "http://127.0.0.1:8003",
        VITE_SUPABASE_URL: AUTH_STAND_IN,
      },
    },
    {
      command: "node e2e/agent-stand-in.ts",
      url: "http://127.0.0.1:8003/resumed",
    },
    {
      command: "node e2e/auth-stand-in.ts",
      url: `${AUTH_STAND_IN}/auth/v1/.well-known/jwks.json`,
    },
    {
      command: "npx vite dashboard --port 5174 --strictPort",
      url: "http://localhost:5174",
      env: {
        UNDERCOVER_API: "http://127.0.0.1:8001",
        VITE_SUPABASE_URL: AUTH_STAND_IN,
        VITE_SUPABASE_PUBLISHABLE_KEY: "stand-in-key",
      },
    },
  ],
});
