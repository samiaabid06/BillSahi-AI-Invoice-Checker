import { useEffect, useState } from "react";
import { api } from "../api";

const fresh = () => ({ description: "", quantity: "", price: "" });
export default function Orders() {
  const [orders, setOrders] = useState(null),
    [lines, setLines] = useState([fresh()]);
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [message, setMessage] = useState("");
  const load = () =>
    api("/orders")
      .then(setOrders)
      .catch((e) => setError(e.message));
  useEffect(() => {
    load();
  }, []);
  async function save(event, order) {
    event.preventDefault();
    const form = event.currentTarget,
      values = Object.fromEntries(new FormData(form));
    const body = order
      ? {
          reference: values.reference,
          order_ref: order.reference,
          quantities: order.lines.map((_, i) => Number(values["q" + i])),
        }
      : {
          ...values,
          lines: lines.map((l) => ({
            description: l.description,
            quantity: Number(l.quantity),
            rate: Math.round(Number(l.price) * 100),
          })),
        };
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await api(order ? "/orders/receipts" : "/orders", { method: "POST", body });
      form.reset();
      if (!order) setLines([fresh()]);
      setMessage("Recorded " + result.reference + ". Pending invoices were checked again.");
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
      window.scrollTo({ top: 0 });
    }
  }
  return (
    <div className="page">
      <h1>Purchasing</h1>
      <p className="muted">
        Record orders and deliveries in INR. Match invoices using the purchase order field during review.
      </p>
      {error && (
        <p role="alert" className="notice">
          {error}
        </p>
      )}
      {message && (
        <p role="status" className="good-note">
          {message}
        </p>
      )}
      <form className="card" onSubmit={(e) => save(e)}>
        <h2>New purchase order</h2>
        <div className="controls">
          {[
            ["reference", "Order number"],
            ["supplier", "Supplier"],
            ["gstin", "Supplier GSTIN"],
          ].map(([key, label]) => (
            <label key={key}>
              {label}
              <input required name={key} />
            </label>
          ))}
        </div>
        {lines.map((line, i) => (
          <div key={i} className="controls">
            {Object.keys(line).map((k, j) => (
              <label key={k}>
                {["Description", "Quantity", "Unit price (₹)"][j]}
                <input
                  required
                  type={j ? "number" : "text"}
                  min={j === 2 ? 0.01 : 1}
                  step={j === 2 ? 0.01 : 1}
                  value={line[k]}
                  onChange={(e) => setLines(lines.map((l, n) => (i === n ? { ...l, [k]: e.target.value } : l)))}
                />
              </label>
            ))}
            {lines.length > 1 && (
              <button className="button" type="button" onClick={() => setLines(lines.filter((_, n) => n !== i))}>
                Remove
              </button>
            )}
          </div>
        ))}
        <div className="controls">
          <button type="button" className="button" onClick={() => setLines([...lines, fresh()])}>
            Add line
          </button>
          <button className="button primary" disabled={busy}>
            Record order
          </button>
        </div>
      </form>
      <h2>Orders and goods receipts</h2>
      {!orders && !error && <p>Loading…</p>}
      {orders?.length === 0 && <p className="muted">No purchase orders recorded.</p>}
      {orders?.map((o) => {
        const received = o.lines.map((_, i) => o.receipts.reduce((a, r) => a + r.quantities[i], 0));
        const done = received.every((v, i) => v === o.lines[i].quantity);
        return (
          <form className="card" key={o.reference} onSubmit={(e) => save(e, o)}>
            <h2>
              {o.reference} · {o.supplier}
            </h2>
            <p className="muted">
              {o.gstin} · {done ? "Received in full" : "Awaiting goods"}
            </p>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Item</th>
                    <th>Price</th>
                    <th>Received / ordered</th>
                    {!done && <th>New units</th>}
                  </tr>
                </thead>
                <tbody>
                  {o.lines.map((l, i) => (
                    <tr key={i}>
                      <td>{l.description}</td>
                      <td>₹{l.rate / 100}</td>
                      <td>
                        {received[i]} / {l.quantity}
                      </td>
                      {!done && (
                        <td>
                          <input
                            type="number"
                            aria-label={"Delivered " + l.description}
                            name={"q" + i}
                            required
                            min="0"
                            max={l.quantity - received[i]}
                            defaultValue="0"
                          />
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {o.receipts.map((r) => (
              <p key={r.reference}>
                {r.reference} · {r.date.slice(0, 10)} · {r.quantities.join(" / ")} units in line order
              </p>
            ))}
            {!done && (
              <div className="controls">
                <label>
                  Receipt number
                  <input required name="reference" />
                </label>
                <button disabled={busy} className="button primary">
                  Record receipt
                </button>
              </div>
            )}
          </form>
        );
      })}
    </div>
  );
}
