import { useEffect, useState } from "react";

import { api } from "../api.js";
import { useSession } from "../App.jsx";

const ROLES = [["uploader", "Uploader"], ["reviewer", "Reviewer"], ["accountant","Accountant"], ["admin", "Admin"]];
const CAN = [
  ["Upload invoices", "uploader"],
  ["Correct, approve or reject invoices", "reviewer"],
  ["See the dashboard and export to Excel", "admin"],
  ["Record orders and receipts","accountant admin"],
  ["Add users and set roles", "admin"],
];

export default function Users() {
  const { user: me } = useSession();
  const [users, setUsers] = useState(null);
  const [adding, setAdding] = useState(false);
  const [resetting, setResetting] = useState(null);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");

  const load = () => api("/admin/users").then(setUsers, (problem) => setError(problem.message));
  useEffect(() => { load(); }, []);

  async function run(action, message) {
    setError("");
    setDone("");
    try { await action(); setDone(message); await load(); return true; } catch (problem) { setError(problem.message); return false; }
  }
  const change = (user, body, message) => run(() => api(`/admin/users/${user.id}`, { method: "PATCH", body }), message);

  async function add(event) {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(event.currentTarget));
    if (await run(() => api("/admin/users", { method: "POST", body }), `${body.email} was added.`)) setAdding(false);
  }
  async function reset(event) {
    event.preventDefault();
    const password = new FormData(event.currentTarget).get("password");
    if (await change(resetting, { password }, `${resetting.email} has a new password and must log in again.`)) setResetting(null);
  }

  return (
    <div className="page">
      <div className="head">
        <div><h1>Users and roles</h1><p className="muted">The role you give here decides what a person can open.</p></div>
        {!adding && <button type="button" className="button primary" onClick={() => setAdding(true)}>Add user</button>}
      </div>
      {error && <div className="notice" role="alert"><p>{error}</p></div>}
      <p className="good-note" role="status" hidden={!done}>{done}</p>

      {adding && (
        <form className="card inline-form" onSubmit={add}>
          <div><label htmlFor="new-email">Work email</label><input id="new-email" name="email" type="email" required autoFocus autoComplete="off" /></div>
          <div><label htmlFor="new-password">First password</label><input id="new-password" name="password" type="password" minLength="10" maxLength="72" required autoComplete="new-password" aria-describedby="password-help" /></div>
          <div><label htmlFor="new-role">Role</label><select id="new-role" name="role">{ROLES.map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select></div>
          <div className="actions"><button type="button" className="button" onClick={() => setAdding(false)}>Cancel</button><button className="button primary">Save user</button></div>
          <p id="password-help" className="muted">Use at least 10 characters.</p>
        </form>
      )}
      {resetting && (
        <form className="card inline-form" onSubmit={reset} key={resetting.id}>
          <div><label htmlFor="reset-password">New password for {resetting.email}</label><input id="reset-password" name="password" type="password" minLength="10" maxLength="72" required autoFocus autoComplete="new-password" /></div>
          <div className="actions"><button type="button" className="button" onClick={() => setResetting(null)}>Cancel</button><button className="button primary">Save password</button></div>
          <p className="muted">Use at least 10 characters.</p>
        </form>
      )}

      <section className="card" aria-label="Users">
        {!users && !error && <p className="muted">Loading…</p>}
        {users && (
          <div className="scroll">
            <table>
              <thead><tr><th scope="col">Email</th><th scope="col">Role</th><th scope="col">Status</th><th scope="col"><span className="hidden">Actions</span></th></tr></thead>
              <tbody>
                {users.map((u) => (
                  <tr key={u.id}>
                    <th scope="row">{u.email}{u.id === me.id && <span className="muted"> (you)</span>}</th>
                    <td><select aria-label={`Role of ${u.email}`} value={u.role} disabled={u.id === me.id} onChange={(e) => change(u, { role: e.target.value }, `The role of ${u.email} was changed.`)}>{ROLES.map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select></td>
                    <td>{u.is_active ? "Active" : <span className="warn-text">Turned off</span>}</td>
                    <td className="end">
                      <button type="button" className="button small" onClick={() => { setResetting(u); window.scrollTo({ top: 0 }); }}>New password</button>
                      {u.id !== me.id && <button type="button" className="button small" onClick={() => change(u, { is_active: !u.is_active }, `${u.email} was turned ${u.is_active ? "off" : "on"}.`)}>{u.is_active ? "Turn off" : "Turn on"}</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card" aria-label="What each role can do">
        <h2>What each role can do</h2>
        <div className="scroll">
          <table>
            <thead><tr><th scope="col">Task</th>{ROLES.map(([v, n]) => <th scope="col" key={v}>{n}</th>)}</tr></thead>
            <tbody>{CAN.map(([task, role]) => <tr key={task}><th scope="row">{task}</th>{ROLES.map(([v]) => <td key={v} className={role.split(" ").includes(v) ? "yes" : "muted"}>{role.split(" ").includes(v) ? "Yes" : "No"}</td>)}</tr>)}</tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
