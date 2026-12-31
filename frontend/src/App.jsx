import { createContext, lazy, Suspense, useContext, useEffect, useState } from "react";
import { Link, Navigate, NavLink, Outlet, Route, Routes, useNavigate } from "react-router-dom";

import { api } from "./api.js";
import Home from "./pages/Home.jsx";
import Login from "./pages/Login.jsx";
import Review from "./pages/Review.jsx";
import ReviewList from "./pages/ReviewList.jsx";
import Upload from "./pages/Upload.jsx";
import Orders from "./pages/Orders.jsx";
import Users from "./pages/Users.jsx";

// The chart library is large, so only the admin downloads it.
const Dashboard = lazy(() => import("./pages/Dashboard.jsx"));

const Session = createContext(null);
export const useSession = () => useContext(Session);

export const HOME_FOR = { accountant:"/orders", uploader: "/upload", reviewer: "/review", admin: "/dashboard" };
const ROLE_NAME = { accountant:"Accountant", uploader: "Uploader", reviewer: "Reviewer", admin: "Admin" };
const MENU = {
  accountant:[["/orders","Purchasing"]],
  uploader: [["/upload", "Upload"]],
  reviewer: [["/review", "Review"]],
  admin: [["/dashboard", "Dashboard"], ["/orders","Purchasing"], ["/users", "Users"]],
};

/** The page is only shown for its role. The backend checks the role again on every request. */
function Private({ role }) {
  const { user, setUser } = useSession();
  const navigate = useNavigate();
  if (!user) return <Navigate to="/login" replace />;
  if (![role].flat().includes(user.role)) return <NoAccess />;

  async function logOut() {
    await api("/auth/logout", { method: "POST" }).catch(() => {});
    setUser(null);
    navigate("/login");
  }

  return (
    <>
      <a className="skip" href="#main">Skip to the page</a>
      <header className="bar">
        <Link to={HOME_FOR[user.role]} className="bar-logo"><img src="/billsahi-logo-on-dark.svg" alt="BillSahi" width="124" height="34" /></Link>
        <nav aria-label="Main">
          {MENU[user.role].map(([to, name]) => <NavLink key={to} to={to}>{name}</NavLink>)}
        </nav>
        <span className="bar-role" title={user.email}>{ROLE_NAME[user.role]}</span>
        <button type="button" className="bar-out" onClick={logOut}>Log out</button>
      </header>
      <main id="main"><Suspense fallback={<p className="loading">Loading…</p>}><Outlet /></Suspense></main>
    </>
  );
}

function NoAccess() {
  const { user } = useSession();
  return (
    <main className="message">
      <h1>Your role cannot open this page</h1>
      <p>You are logged in as {ROLE_NAME[user.role].toLowerCase()}. Ask your admin if you need more access.</p>
      <Link className="button primary" to={HOME_FOR[user.role]}>Go to my page</Link>
    </main>
  );
}

function NotFound() {
  return (
    <main className="message">
      <h1>This page does not exist</h1>
      <p>The address may have a typing mistake.</p>
      <Link className="button primary" to="/">Go to the home page</Link>
    </main>
  );
}

export default function App() {
  const [user, setUser] = useState(undefined);

  useEffect(() => {
    api("/auth/me").then(setUser, () => setUser(null));
    const loggedOut = () => setUser(null);
    window.addEventListener("logged-out", loggedOut);
    return () => window.removeEventListener("logged-out", loggedOut);
  }, []);

  if (user === undefined) return <p className="loading">Loading…</p>;
  return (
    <Session.Provider value={{ user, setUser }}>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/login" element={<Login />} />
        <Route element={<Private role="uploader" />}>
          <Route path="/upload" element={<Upload />} />
        </Route>
        <Route element={<Private role="reviewer" />}>
          <Route path="/review" element={<ReviewList />} />
          <Route path="/review/:id" element={<Review />} />
        </Route>
        <Route element={<Private role={["admin","accountant"]} />}><Route path="/orders" element={<Orders/>}/></Route>
        <Route element={<Private role="admin" />}>
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/users" element={<Users />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Session.Provider>
  );
}
