import { Link } from "react-router-dom";

export function NotFoundPage() {
  return <section className="not-found"><h1>Page not found</h1><p>The requested dashboard page does not exist.</p><Link to="/overview">Return to overview</Link></section>;
}
