// Stands in for auth.ts in the unit tests, so none reaches Supabase.

type Listener = (signedIn: boolean, ended: boolean) => void;

const listeners = new Set<Listener>();
let current = true;

function tell(ended: boolean) {
  for (const listener of listeners) listener(current, ended);
}

export function setSignedIn(signedIn: boolean) {
  current = signedIn;
  tell(false);
}

export function signIn(_email: string, password: string): Promise<void> {
  if (password === "wrong")
    return Promise.reject(new Error("That email or password isn't right."));
  setSignedIn(true);
  return Promise.resolve();
}

export function signOut(): Promise<void> {
  setSignedIn(false);
  return Promise.resolve();
}

export function endSession(): Promise<void> {
  current = false;
  tell(true);
  return Promise.resolve();
}

export const accessToken = () =>
  Promise.resolve(current ? "test-token" : undefined);

export function watchSession(listener: Listener): () => void {
  listeners.add(listener);
  listener(current, false);
  return () => {
    listeners.delete(listener);
  };
}
