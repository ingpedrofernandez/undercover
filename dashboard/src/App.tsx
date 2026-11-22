import {
  Link,
  NavLink,
  Navigate,
  Outlet,
  Route,
  Routes,
  useLocation,
} from "react-router";
import { Message } from "./components/Message";
import { ClaimPage } from "./pages/ClaimPage";
import { ConfigurationPage } from "./pages/ConfigurationPage";
import { EvaluationPage } from "./pages/EvaluationPage";
import { ImprovementPage } from "./pages/ImprovementPage";
import { QueuePage } from "./pages/QueuePage";
import { ScoreboardPage } from "./pages/ScoreboardPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SignInPage } from "./pages/SignInPage";
import { SessionProvider } from "./session";
import { useSession } from "./sessionContext";

// A section's link also shows as current on the pages inside that section.
const activeWithin =
  (pathname: string, prefix: string) =>
  ({ isActive }: { isActive: boolean }) =>
    isActive || pathname.startsWith(prefix) ? "active" : "";

function SignedInShell() {
  const { signedIn, handler, error, signOut } = useSession();
  const location = useLocation();

  if (signedIn === false)
    return (
      <Navigate
        to="/sign-in"
        replace
        state={{ from: location.pathname + location.search }}
      />
    );
  if (!handler)
    return (
      <main className="page">
        <Message error={error} />
      </main>
    );

  return (
    <>
      <header className="header">
        <Link to="/" className="brand">
          UnderCover <span className="tagline">claims</span>
        </Link>
        <nav className="nav" aria-label="Main">
          <NavLink
            to="/"
            end
            className={activeWithin(location.pathname, "/claims/")}
          >
            Queue
          </NavLink>
          <NavLink
            to="/scoreboard"
            className={activeWithin(location.pathname, "/evaluations/")}
          >
            Scoreboard
          </NavLink>
          <NavLink to="/improvement">Improvement</NavLink>
          <NavLink to="/configuration">Configuration</NavLink>
          <NavLink to="/settings">Settings</NavLink>
        </nav>
        <div className="who">
          <span>
            <strong>{handler.name}</strong>{" "}
            <span className="muted small">{handler.role}</span>
          </span>
          <button type="button" className="button-quiet" onClick={signOut}>
            Sign out
          </button>
        </div>
      </header>
      <main className="page">
        <Outlet />
      </main>
    </>
  );
}

export function App() {
  return (
    <SessionProvider>
      <Routes>
        <Route path="/sign-in" element={<SignInPage />} />
        <Route element={<SignedInShell />}>
          <Route path="/" element={<QueuePage />} />
          <Route path="/claims/:claimId" element={<ClaimPage />} />
          <Route path="/scoreboard" element={<ScoreboardPage />} />
          <Route path="/evaluations/:runId" element={<EvaluationPage />} />
          <Route path="/improvement" element={<ImprovementPage />} />
          <Route path="/configuration" element={<ConfigurationPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<p className="message">Page not found</p>} />
        </Route>
      </Routes>
    </SessionProvider>
  );
}
