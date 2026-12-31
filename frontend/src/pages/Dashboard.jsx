import { useEffect, useState } from "react";
import Register from "./Register";
import { Tooltip, Bar, BarChart, LabelList, ResponsiveContainer, XAxis, YAxis } from "recharts";

import { api, rupees } from "../api.js";

export default function Dashboard() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const load = () =>
      api("/admin/dashboard").then(
        (d) => {
          setData(d);
          setError("");
        },
        (problem) => setError(problem.message),
      );
    load();
    const timer = setInterval(load, 10000);
    return () => clearInterval(timer);
  }, []);

  if (!data)
    return (
      <div className="page">
        {error ? (
          <div className="notice" role="alert">
            <p>{error}</p>
          </div>
        ) : (
          <p className="muted">Loading…</p>
        )}
      </div>
    );

  const c = data.counts;
  const parts = [
    ["Approved automatically", c.auto_approved, "#00509e"],
    ["Approved by a reviewer", c.approved, "#007acc"],
    ["Waiting for review", c.needs_review, "#ffcc66"],
    ["Rejected", c.rejected, "#66a3ff"],
  ];
  const decided = parts.reduce((sum, [, n]) => sum + n, 0);
  const others = [
    [c.queued + c.processing, "being processed"],
    [c.failed, "not processed because the file could not be read"],
  ].filter(([n]) => n);

  return (
    <div className="page">
      <div className="head">
        <h1>Dashboard</h1>
        <a className="button primary" href="/api/admin/export.xlsx" download>
          Export to Excel
        </a>
      </div>
      {error && (
        <div className="notice" role="alert">
          <p>{error}</p>
        </div>
      )}

      {data.demo > 0 && (
        <p className="notice">Includes {data.demo} processed demo invoices. Totals include these examples.</p>
      )}
      <div className="metrics">
        {[
          [
            "Processing success",
            decided + c.failed ? Math.round((100 * decided) / (decided + c.failed)) + "%" : "—",
          ],
          ["Open risk exposure", "₹" + data.exposure.toLocaleString("en-IN")],
          ["Possible duplicates", data.duplicates],
          ["GST issues", data.gst],
          ["Mean OCR confidence", data.confidence === null ? "—" : data.confidence + "%"],
        ].map(([name, value]) => (
          <div className="card" key={name}>
            <span>{name}</span>
            <strong>{value}</strong>
          </div>
        ))}
      </div>
      <section className="card" aria-label="Invoice status">
        <p className="big">
          <strong>{decided}</strong> {decided === 1 ? "invoice" : "invoices"} checked
          {decided > 0 && `, ${Math.round((100 * c.auto_approved) / decided)}% without a person`}
        </p>
        {decided > 0 && (
          <div className="stack" aria-hidden="true">
            {parts
              .filter(([, n]) => n)
              .map(([name, n, color]) => (
                <span key={name} style={{ flexGrow: n, background: color }} />
              ))}
          </div>
        )}
        <ul className="key">
          {parts.map(([name, n, color]) => (
            <li key={name}>
              <span style={{ background: color }} aria-hidden="true" />
              <strong>{n}</strong> {name}
            </li>
          ))}
        </ul>
        {others.length > 0 && (
          <p className="muted">Also {others.map(([n, text]) => `${n} ${text}`).join(" and ")}.</p>
        )}
      </section>

      <div className="split dash">
        <section className="card" aria-label="Waiting for review">
          <h2>Waiting for review</h2>
          {data.waiting.length === 0 ? (
            <p className="muted">No bills are waiting.</p>
          ) : (
            <>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Vendor</th>
                      <th scope="col">Invoice</th>
                      <th scope="col" className="num">
                        Total
                      </th>
                      <th scope="col">Why it was flagged</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.waiting.map((b) => (
                      <tr key={b.id}>
                        <th scope="row">{b.vendor ?? b.file_name}</th>
                        <td>{b.invoice_number ?? "–"}</td>
                        <td className="num">{rupees(b.total, b.currency)}</td>
                        <td>{b.flags.join(", ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="muted">
                Showing {data.waiting.length} of {c.needs_review}
              </p>
            </>
          )}
        </section>
        <section className="card" aria-label="Top vendors by approved spend">
          <h2>Top vendors by approved spend</h2>
          {data.vendors.length === 0 ? (
            <p className="muted">Vendors appear here after the first approved bill.</p>
          ) : (
            <ResponsiveContainer width="100%" height={data.vendors.length * 56 + 8}>
              <BarChart
                data={data.vendors}
                layout="vertical"
                margin={{ top: 18, right: 96, bottom: 0, left: 0 }}
                accessibilityLayer={false}
              >
                <XAxis type="number" hide domain={[0, "dataMax"]} />
                <YAxis type="category" dataKey="name" hide />
                <Bar dataKey="rupees" fill="#007acc" barSize={12} isAnimationActive={false}>
                  <LabelList
                    dataKey="name"
                    content={({ x, y, value }) => (
                      <text x={x} y={y - 7} fontSize="14" fill="#14213a">
                        {value}
                      </text>
                    )}
                  />
                  <LabelList
                    dataKey="total"
                    position="right"
                    formatter={rupees}
                    fontSize={14}
                    fontWeight={500}
                    fill="#14213a"
                  />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          )}
          <table className="hidden">
            <caption>Approved spend</caption>
            <tbody>
              {data.vendors.map((v) => (
                <tr key={v.name}>
                  <th scope="row">{v.name}</th>
                  <td>
                    {rupees(v.total)}, {v.bills} bills
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>

      <div className="split">
        <section className="card">
          <h2>Approved spend by invoice month · INR</h2>
          {data.months.length ? (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={data.months}>
                <XAxis dataKey="month" />
                <YAxis width={86} />
                <Tooltip formatter={(v) => "₹" + v.toLocaleString("en-IN")} />
                <Bar dataKey="spend" fill="#00509e" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <p>No dated approvals yet.</p>
          )}
          <p className="muted">
            Exposure sums pending invoices with positive risk scores. Spend and exposure exclude {data.foreign}{" "}
            non-INR records. Missing currency defaults to INR.
          </p>
        </section>
        <section className="card">
          <h2>Vendor risk · mean points per invoice</h2>
          <ul className="reasons">
            {["Low", "Medium", "High"].map((k) => (
              <li key={k}>
                <strong>{data.distribution[k] || 0}</strong> {k} risk
              </li>
            ))}
          </ul>
          {!data.ranked.length && <p>No vendors scored yet.</p>}
          {data.ranked.map((r) => (
            <div className="ranking" key={r.id}>
              <span>
                {r.name} ({r.count})
              </span>
              <meter min="0" max="100" value={r.points} aria-label={r.name} />
              <strong>{r.points}</strong>
            </div>
          ))}
        </section>
      </div>
      <section className="card" aria-label="Current flags">
        <h2>Current flags</h2>
        {data.flags.length === 0 ? (
          <p className="muted">No flags yet.</p>
        ) : (
          <ul className="reasons">
            {data.flags.map((f) => (
              <li key={f.label}>
                <strong>{f.count}</strong> {f.label}
              </li>
            ))}
          </ul>
        )}
        <p className="muted">
          {data.extractor === "rules"
            ? "Field extraction uses rules. No LayoutLMv3 checkpoint is active."
            : data.extractor === "layoutlmv3-adapter"
              ? "LayoutLMv3 suggests missing fields for reviewer confirmation."
              : "Fields are read with the trained LayoutLMv3 model."}
          {data.average_seconds && ` One bill takes ${data.average_seconds} seconds on average.`}
        </p>
        {data.engines.map((e) => (
          <p key={e.name}>
            {e.name} · {e.count} timed invoices · mean {e.ms} ms
          </p>
        ))}
        <p className="muted">
          {data.corrections} {data.corrections === 1 ? "invoice" : "invoices"} with corrections. OCR confidence
          measures recognition certainty. Accuracy requires labeled examples.
        </p>
      </section>
      {data.benchmarks.length > 0 && (
        <details className="card">
          <summary>Synthetic evaluation · separate from uploaded invoices</summary>
          {data.benchmarks.map((b) => (
            <p key={b.seed}>
              {b.scores
                ? `LayoutLMv3 · ${b.scans} OCR scans · Field macro F1 · Rules ${b.scores.rules.toFixed(3)} · Adapter ${b.scores.adapter.toFixed(3)} · Hybrid ${b.scores.hybrid.toFixed(3)}`
                : b.bills
                ? "OCR and rules · " +
                  b.bills +
                  " invoices · CER " +
                  (100 * b.cer).toFixed(2) +
                  "% · WER " +
                  (100 * b.wer).toFixed(2) +
                  "% · All core fields exact " +
                  (100 * b.exact_all_fields).toFixed(2) +
                  "% · Line accuracy " +
                  (100 * b.line_accuracy).toFixed(2) +
                  "%"
                : "Isolation Forest · " +
                  b.test +
                  " test amounts · Precision " +
                  b.precision.toFixed(3) +
                  " · Recall " +
                  b.recall.toFixed(3) +
                  " · F1 " +
                  b.f1.toFixed(3) +
                  " · PR-AUC " +
                  b.pr_auc.toFixed(3)}
            </p>
          ))}
        </details>
      )}
      <Register snapshot={data} />
    </div>
  );
}
