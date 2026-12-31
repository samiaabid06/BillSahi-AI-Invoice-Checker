import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { api, day } from "../api.js";

const blankItem = { description: "", quantity: "", rate: "", tax:"", amount: "" };
const toForm = (bill) => ({
  fields: Object.fromEntries(bill.fields.map((f) => [f.name, f.value ?? ""])),
  items: bill.items.map((x) => ({ description: x.description, quantity: x.quantity ?? "", rate: x.rate ?? "", tax:x.tax??"", amount: x.amount ?? "" })),
});

function sureness(field,threshold) {
  if (field.source === "reviewer") return ["Checked by you", ""];
  if (!field.value) return ["Not found", ["cgst", "sgst", "igst", "buyer_name", "buyer_gstin","currency","po_number","payment_terms"].includes(field.name) ? "" : "low"];
  const percent = Math.floor(field.confidence * 100);
  if (field.source === "adapter") return [`AI · ${percent}% · check`, "low"];
  return field.confidence < threshold ? [`${percent}%, check`, "low"] : [`${percent}% sure`, ""];
}

function Pages({ bill, active }) {
  const spot = useRef(null);
  useEffect(() => { spot.current?.scrollIntoView({ block: "nearest" }); }, [active]);
  return (
    <section className="paper" aria-label="Original invoice">
      {Array.from({ length: bill.page_count }, (_, n) => (
        <div key={n} className="sheet">
          <img src={`/api/reviews/${bill.id}/pages/${n}`} alt={`Invoice page ${n + 1}`} />
          {active?.box && active.page === n && (
            <span ref={spot} className="spot" style={{ left: `${active.box[0] / 10}%`, top: `${active.box[1] / 10}%`, width: `${(active.box[2] - active.box[0]) / 10}%`, height: `${(active.box[3] - active.box[1]) / 10}%` }} />
          )}
        </div>
      ))}
    </section>
  );
}

function Decision({ kind, needsNote, busy, onCancel, onSend }) {
  const [note, setNote] = useState("");
  const dialog = useRef(null);
  useEffect(() => { dialog.current?.showModal(); }, []);
  const approve = kind === "approved";
  return (
    <dialog ref={dialog} onCancel={onCancel} aria-labelledby="decision-title">
      <form onSubmit={(e) => { e.preventDefault(); onSend(note); }}>
        <h2 id="decision-title">{approve ? "Approve this bill?" : "Reject this bill?"}</h2>
        <p>{approve ? "This bill still has flags. Write why it is safe to pay." : "The uploader will see your reason."}</p>
        <label htmlFor="note">Reason</label>
        <textarea id="note" rows="3" maxLength="500" required={needsNote} value={note} onChange={(e) => setNote(e.target.value)} />
        <div className="actions">
          <button type="button" className="button" onClick={onCancel}>Cancel</button>
          <button className="button primary" disabled={busy}>{approve ? "Approve bill" : "Reject bill"}</button>
        </div>
      </form>
    </dialog>
  );
}

export default function Review() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [bill, setBill] = useState(null);
  const [form, setForm] = useState(null);
  const [active, setActive] = useState(null);
  const [asking, setAsking] = useState(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);

  const show = (data) => { setBill(data); setForm(toForm(data)); };
  useEffect(() => {
    setBill(null);
    setError("");
    api(`/reviews/${id}`).then(show, (problem) => setError(problem.message));
  }, [id]);

  const changed = useMemo(() => bill && form && JSON.stringify(form) !== JSON.stringify(toForm(bill)), [bill, form]);

  if (!bill) {
    return <div className="page">{error ? <div className="notice" role="alert"><p>{error}</p></div> : <p className="muted">Loading…</p>}<p><Link to="/review">Back to the list</Link></p></div>;
  }

  const open = bill.status === "needs_review";
  const edit = (name, value) => setForm({ ...form, fields: { ...form.fields, [name]: value } });
  const editItem = (i, name, value) => setForm({ ...form, items: form.items.map((x, n) => (n === i ? { ...x, [name]: value } : x)) });

  async function run(action) {
    setBusy(true);
    setError("");
    setSaved("");
    try { await action(); } catch (problem) { setError(problem.message); window.scrollTo({ top: 0 }); }
    setBusy(false);
  }

  const save = () => run(async () => {
    const before = toForm(bill);
    const fields = Object.fromEntries(Object.entries(form.fields).filter(([k, v]) => v !== before.fields[k]));
    // Only the explicit confirmation action verifies unchanged low-confidence fields.
    if(!changed) for (const f of bill.fields) if (f.value && (f.confidence < bill.threshold || f.source === "adapter") && !(f.name in fields)) fields[f.name] = form.fields[f.name];
    const items = JSON.stringify(form.items) !== JSON.stringify(before.items)
      ? form.items.map((x) => ({ description: x.description, quantity: x.quantity === "" ? null : Number(x.quantity), tax:x.tax||null, rate: String(x.rate) || null, amount: String(x.amount) || null }))
      : undefined;
    const data = await api(`/reviews/${id}`, { method: "PATCH", body: { fields, items } });
    show(await api("/reviews/"+id));
    setSaved(data.problems.length ? "Saved. The checks ran again." : "Saved. All checks passed now.");
  });

  const decide = (decision, note) => run(async () => {
    setAsking(null);
    await api(`/reviews/${id}/decision`, { method: "POST", body: { decision, note } });
    navigate("/review", { state: { done: `${bill.vendor ?? bill.file_name}${bill.invoice_number ? `, ${bill.invoice_number}` : ""} was ${decision}.` } });
  });

  const unsure = bill.fields.some((f) => f.value && (f.confidence < bill.threshold || f.source === "adapter") && f.source !== "reviewer");
  return (
    <div className="page">
      <p className="back"><Link to="/review">Back to the list</Link></p>
      <div className="head">
        <div>
          <h1>{bill.vendor ?? "Unknown vendor"}{bill.invoice_number && `, ${bill.invoice_number}`}</h1>
          <p className="muted">{bill.file_name}, {bill.page_count} {bill.page_count === 1 ? "page" : "pages"}. Uploaded {day(bill.created_at)}.</p>
        </div>
        {open ? (
          <div className="actions">
            <button type="button" className="button" disabled={busy} onClick={() => setAsking("rejected")}>Reject invoice</button>
            <button type="button" className="button primary" disabled={busy || changed} title={changed ? "Save your changes first" : undefined} onClick={() => (bill.problems.length ? setAsking("approved") : decide("approved", ""))}>Approve invoice</button>
          </div>
        ) : <strong>This bill was already decided.</strong>}
      </div>

      {error && <div className="notice" role="alert"><p>{error}</p></div>}
      <p className="good-note" role="status" hidden={!saved}>{saved}</p>
      {bill.extractor === "rules" && <p className="info">No trained model is installed, so the fields were read with fixed rules. Check them carefully.</p>}
      <section className="card">
        <strong>{bill.demo&&"Demo · "}{bill.level} risk · {bill.risk}/100</strong> · {bill.po_ref?"Order "+bill.po_ref:"No order linked"}
        <details><summary>Status history</summary>{bill.history?.map((h,i)=><p key={i}>{new Date(h.at).toLocaleString()} · {h.action.replaceAll("_"," ")} · {h.detail} {h.actor&&" · User #"+h.actor}</p>)}</details>
      </section>
      {bill.problems.length > 0 && (
        <ul className="notice" aria-label="Flags">
          {bill.problems.map((p, i) => <li key={i}><strong>{p.label}</strong> <span>{p.reason} {p.action}</span></li>)}
        </ul>
      )}

      <div className="split">
        <Pages bill={bill} active={bill.fields.find((f) => f.name === active)} />
        <section className="card" aria-label="Extracted data">
          <h2>Extracted data</h2>
          <p className="muted">Select a field to find it on the invoice.</p>
          <fieldset disabled={!open || busy}>
            <div className="fields">
              {bill.fields.map((f) => {
                const [text, low] = sureness(f,bill.threshold);
                return (
                  <div key={f.name} className={bill.problems.some(p=>p.field===f.name)?"low":low}>
                    <label htmlFor={f.name}>{f.label}</label>
                    <input id={f.name} type="text" value={form.fields[f.name]} aria-describedby={`${f.name}-sure`} onFocus={() => setActive(f.name)} onChange={(e) => edit(f.name, e.target.value)} />
                    <span id={`${f.name}-sure`}>{text}</span>
                  </div>
                );
              })}
            </div>
            <h2 className="gap">Items</h2>
            {form.items.length === 0 && <p className="muted">No items were found.</p>}
            {form.items.length > 0 && (
              <div className="scroll">
                <table className="items">
                  <thead><tr><th scope="col">Item</th><th scope="col">Qty</th><th scope="col">Rate</th><th scope="col">Amount</th><th scope="col">Tax</th></tr></thead>
                  <tbody>
                    {form.items.map((x, i) => (
                      <tr key={i}>
                        <td><input aria-label={`Item ${i + 1} name`} value={x.description} onChange={(e) => editItem(i, "description", e.target.value)} /></td>
                        <td><input aria-label={`Item ${i + 1} quantity`} type="number" min="0" step="any" value={x.quantity} onChange={(e) => editItem(i, "quantity", e.target.value)} /></td>
                        <td><input aria-label={`Item ${i + 1} rate`} inputMode="decimal" value={x.rate} onChange={(e) => editItem(i, "rate", e.target.value)} /></td>
                        <td><input aria-label={`Item ${i + 1} amount`} inputMode="decimal" value={x.amount} onChange={(e) => editItem(i, "amount", e.target.value)} /></td>
                        <td><input aria-label={"Line tax "+(i+1)} value={x.tax} onChange={e=>editItem(i,"tax",e.target.value)}/></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {open && (
              <div className="actions left">
                <button type="button" className="button primary" disabled={!changed && !unsure} onClick={save}>{changed ? "Save changes and check again" : "Confirm values and check again"}</button>
                <button type="button" className="button" onClick={() => setForm({ ...form, items: [...form.items, blankItem] })}>Add item</button>
              </div>
            )}
          </fieldset>
        </section>
      </div>
      {asking && <Decision kind={asking} needsNote busy={busy} onCancel={() => setAsking(null)} onSend={(note) => decide(asking, note)} />}
    </div>
  );
}
