import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import { api, day, rupees } from "../api.js";

export default function ReviewList() {
  const [bills, setBills] = useState(null);
  const [error, setError] = useState("");
  const done = useLocation().state?.done;

  useEffect(() => {
    const load = () => api("/reviews").then((rows) => { setBills(rows); setError(""); }, (problem) => setError(problem.message));
    load();
    const timer = setInterval(load, 10000);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="page">
      <h1>Bills to review</h1>
      {done && <p className="good-note" role="status">{done}</p>}
      {error && <div className="notice" role="alert"><p>{error}</p></div>}
      <section className="card" aria-label="Waiting bills">
        {!bills && !error && <p className="muted">Loading…</p>}
        {bills?.length === 0 && <p className="muted">No bills are waiting. New doubtful bills appear here by themselves.</p>}
        {bills?.length > 0 && (
          <div className="scroll">
            <table className="queue">
              <thead><tr><th scope="col">Vendor</th><th scope="col">Invoice</th><th scope="col" className="num">Total</th><th scope="col">Why it was flagged</th><th scope="col">Uploaded</th><th scope="col"><span className="hidden">Open</span></th></tr></thead>
              <tbody>
                {bills.map((b) => (
                  <tr key={b.id}>
                    <th scope="row">{b.vendor ?? b.file_name}</th>
                    <td>{b.invoice_number ?? "–"}</td>
                    <td className="num">{rupees(b.total,b.currency)}</td>
                    <td className="warn-text">{b.level} · {b.risk}/100 · {b.flags.join(", ")}</td>
                    <td className="nowrap">{day(b.created_at)}</td>
                    <td className="end"><Link className="button small" to={`/review/${b.id}`} aria-label={`Review ${b.vendor ?? b.file_name} ${b.invoice_number ?? ""}`}>Review</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
