import { useState } from "react";
import { Link, Navigate } from "react-router-dom";

import { api } from "../api.js";
import { HOME_FOR, useSession } from "../App.jsx";

export default function Login() {
  const { user, setUser } = useSession();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to={HOME_FOR[user.role]} replace />;

  async function submit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      setUser(await api("/auth/login", { method: "POST", body: { email: form.get("email"), password: form.get("password") } }));
    } catch (problem) {
      setError(problem.message);
      setBusy(false);
    }
  }

  return (
    <>
      <header className="bar plain"><Link to="/" className="bar-logo"><img src="/billsahi-logo-on-dark.svg" alt="BillSahi, home page" width="146" height="40" /></Link></header>
      <main className="login">
        <h1>Log in</h1>
        <p>Your email opens the page for your role.</p>
        <form className="card" onSubmit={submit}>
          <label htmlFor="email">Work email</label>
          <input id="email" name="email" type="email" autoComplete="username" required autoFocus />
          <label htmlFor="password">Password</label>
          <input id="password" name="password" type="password" autoComplete="current-password" required />
          <p className="error" role="alert">{error}</p>
          <button className="button primary wide" disabled={busy}>{busy ? "Logging in…" : "Log in"}</button>
        </form>
        <p>No account? Ask your admin to add you.</p>
      </main>
    </>
  );
}
