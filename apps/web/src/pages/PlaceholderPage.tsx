import { useLocation } from "react-router-dom";

export function PlaceholderPage() {
  const location = useLocation();
  const title = location.pathname.split("/").filter(Boolean).join(" ").replaceAll("-", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
  return <div><span className="demo-badge">Demonstration data</span><h1>{title}</h1><p className="placeholder-copy">This navigation area is reserved for a future Phase 0+ feature.</p></div>;
}
