export function StatusCard({ title, status, detail }: { title: string; status: string; detail: string }) {
  return <article className="status-card"><div><strong>{title}</strong><span className="status-label">{status}</span></div><p>{detail}</p></article>;
}
