// What a page shows in place of its data: loading, or an error with what to do.
export function StatePanel({ error }: Readonly<{ error?: Error }>) {
  if (!error)
    return (
      <p className="state" role="status">
        Loading...
      </p>
    );
  return (
    <div className="state" role="alert">
      <p>{error.message}</p>
      <p className="muted small">
        Refresh the page to try again. If it keeps happening, check that the
        backend is running.
      </p>
    </div>
  );
}
