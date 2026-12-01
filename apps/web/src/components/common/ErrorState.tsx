export function ErrorState({ message = "Unable to load demonstration data." }: { message?: string }) {
  return <div className="error-state" role="alert">{message}</div>;
}
