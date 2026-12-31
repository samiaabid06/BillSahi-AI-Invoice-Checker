import { useEffect, useState } from "react";
import { api, STATUS, rupees } from "../api";

export default function Register({ snapshot }) {
  const [filters, set] = useState({ q: "", status: "", sort: "newest", page: 1 });
  const [result, show] = useState(null),
    [error, fail] = useState("");
  const update = (key) => (e) => set({ ...filters, [key]: e.target.value, page: 1 });
  useEffect(() => {
    let live = true;
    const timer = setTimeout(
      () =>
        api("/admin/register?" + new URLSearchParams(filters)).then(
          (r) => {
            if (live) {
              show(r);
              fail("");
            }
          },
          (e) => {
            if (live) fail(e.message);
          },
        ),
      200,
    );
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [filters, snapshot]);
  return (
    <section className="card">
      <div className="head">
        <h2>Invoice register</h2>
        <a href="/api/admin/export.csv" download>
          Download all as CSV
        </a>
      </div>
      <div className="controls">
        <label>
          Search
          <input type="search" placeholder="Vendor, number or filename" value={filters.q} onChange={update("q")} />
        </label>
        <label>
          Status
          <select onChange={update("status")}>
            <option value="">All statuses</option>
            {Object.entries(STATUS).map(([k, v]) => (
              <option key={k} value={k}>
                {v.text}
              </option>
            ))}
          </select>
        </label>
        <label>
          Sort by
          <select onChange={update("sort")}>
            <option value="newest">Newest</option>
            <option value="oldest">Oldest</option>
            <option value="amount">Largest total</option>
            <option value="vendor">Vendor</option>
          </select>
        </label>
      </div>
      {error ? (
        <p role="alert">{error}</p>
      ) : !result ? (
        <p>Loading…</p>
      ) : (
        <>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {["Invoice", "Supplier", "Order", "Status", "Risk", "Total"].map((x) => (
                    <th key={x}>{x}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {result.rows.map((r) => (
                  <tr key={r.id}>
                    <th scope="row">
                      {r.invoice_number || r.file_name}
                      {r.demo && " · Demo"}
                    </th>
                    <td>{r.vendor || "—"}</td>
                    <td>{r.po_ref || "—"}</td>
                    <td>{STATUS[r.status].text}</td>
                    <td>
                      {["queued", "processing", "failed"].includes(r.status) ? "—" : r.level + " · " + r.risk}
                    </td>
                    <td>{rupees(r.total, r.currency)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="controls">
            <span>{result.count ? result.count + " results · Page " + filters.page : "No matching invoices"}</span>
            <button
              className="button small"
              disabled={filters.page <= 1}
              onClick={() => set({ ...filters, page: filters.page - 1 })}
            >
              Previous
            </button>
            <button
              className="button small"
              disabled={10 * filters.page >= result.count}
              onClick={() => set({ ...filters, page: filters.page + 1 })}
            >
              Next
            </button>
          </div>
        </>
      )}
    </section>
  );
}
