import { createClient } from "@supabase/supabase-js";

const supabase = createClient(
  import.meta.env.VITE_SUPABASE_URL as string,
  import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY as string,
);

const WRONG_PASSWORD = 400;
let endedByBackend = false;

export async function signIn(email: string, password: string): Promise<void> {
  const { error } = await supabase.auth.signInWithPassword({ email, password });
  if (!error) return;
  throw new Error(
    error.status === WRONG_PASSWORD
      ? "That email or password isn't right."
      : "Sign-in isn't available right now. Try again in a moment.",
  );
}

export async function signOut(): Promise<void> {
  await supabase.auth.signOut({ scope: "local" });
}

// Ends the session after the backend refuses its token.
export async function endSession(): Promise<void> {
  endedByBackend = true;
  await signOut();
}

export async function accessToken(): Promise<string | undefined> {
  const { data } = await supabase.auth.getSession();
  return data.session?.access_token;
}

// Calls listener now and on every change, saying whether someone is signed in
// and whether the backend ended their session. Returns how to stop listening.
export function watchSession(
  listener: (signedIn: boolean, ended: boolean) => void,
): () => void {
  const { data } = supabase.auth.onAuthStateChange((_event, session) => {
    listener(session !== null, endedByBackend);
    if (session === null) endedByBackend = false;
  });
  return () => {
    data.subscription.unsubscribe();
  };
}
