import { useCallback, useEffect, useRef, useState } from "react";

import { api, day, rupees, STATUS } from "../api.js";

const STEPS = [["clean", "Clean image"], ["read", "Read text"], ["extract", "Find fields"], ["rules", "Check GST"], ["history", "Check history"]];

function Progress({ bill }) {
  const now = STEPS.findIndex(([key]) => key === bill.step);
  return (
    <ol className="progress" aria-label={`Step ${now + 1} of ${STEPS.length}`}>
      {STEPS.map(([key, name], i) => <li key={key} className={i < now ? "done" : i === now ? "now" : ""}>{name}</li>)}
    </ol>
  );
}

function Row({ bill }) {
  const status = STATUS[bill.status];
  return (
    <li>
      <div className="row-top">
        <div>
          <strong>{bill.file_name}</strong>{bill.demo&&" · Demo"}
          {bill.vendor && <span className="muted"> {bill.vendor}{bill.invoice_number && `, ${bill.invoice_number}`}{bill.total && `, ${rupees(bill.total,bill.currency)}`}</span>}
          {bill.status === "needs_review" && <p className="warn-text">{bill.flags.join(", ")}</p>}
          {bill.status === "rejected" && bill.note && <p className="warn-text">Reason: {bill.note}</p>}
          {bill.error && <p className="warn-text">{bill.error}</p>}
        </div>
        <div className="row-end"><span className={`status ${status.tone}`}>{status.text}</span><span className="muted">{day(bill.created_at)}</span></div>
      </div>
      {bill.status === "processing" && <Progress bill={bill} />}
    </li>
  );
}

export default function Upload() {
  const [bills, setBills] = useState(null);
  const [errors, setErrors] = useState([]);
  const [sending, setSending] = useState(0);
  const [demo,setDemo]=useState(false);
  const [over, setOver] = useState(false);
  const input = useRef(null);

  const load = useCallback(() => api("/invoices").then((rows) => {
    setBills(rows);
    setErrors((old) => old.filter((x) => x.id !== "load"));
  }, (problem) => setErrors((old) => [...old.filter((x) => x.id !== "load"), { id: "load", text: problem.message }])), []);

  const working = bills?.some((b) => b.status === "queued" || b.status === "processing");
  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (!working) return undefined;
    const timer = setInterval(load, 1200);
    return () => clearInterval(timer);
  }, [working, load]);

  async function send(files) {
    const list = [...files];
    if (!list.length) return;
    setErrors([]);
    setSending(list.length);
    for (const file of list) {
      try {
        const body = new FormData();
        body.append("file", file);
        await api("/invoices?demo="+demo, { method: "POST", body });
      } catch (problem) {
        setErrors((old) => [...old, { id: `${file.name}-${old.length}`, text: `${file.name}: ${problem.message}` }]);
      }
      setSending((n) => n - 1);
      await load();
    }
    if (input.current) input.current.value = "";
  }

  return (
    <div className="page narrow">
      <h1>Upload invoices</h1>
      <label className="demo"><input type="checkbox" checked={demo} disabled={!!sending} onChange={e=>setDemo(e.target.checked)}/> Demo batch · fictional invoices</label>
      <section
        className={`drop ${over ? "over" : ""}`}
        aria-label="Choose files"
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); if (!sending) send(e.dataTransfer.files); }}
      >
        <svg aria-hidden="true" width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="#003366" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M12 15V4M8 8l4-4 4 4M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4" /></svg>
        <p className="drop-title">Drop invoices here</p>
        <input ref={input} id="files" className="hidden-input" type="file" multiple accept=".pdf,.jpg,.jpeg,.png" disabled={sending > 0} onChange={(e) => send(e.target.files)} />
        <label htmlFor="files" className={`button primary ${sending ? "off" : ""}`}>{sending ? `Uploading, ${sending} left` : "Choose files"}</label>
        <p className="muted">PDF, JPG or PNG, up to 10 MB each</p>
      </section>

      {errors.length > 0 && <div className="notice" role="alert">{errors.map((x) => <p key={x.id}>{x.text}</p>)}</div>}

      <section className="card" aria-label="My bills">
        <h2>My bills</h2>
        {!bills && !errors.length && <p className="muted">Loading…</p>}
        {bills?.length === 0 && <p className="muted">You have not uploaded a bill yet. Choose a file above to start.</p>}
        {bills?.length > 0 && <ul className="bills">{bills.map((b) => <Row key={b.id} bill={b} />)}</ul>}
      </section>
    </div>
  );
}
