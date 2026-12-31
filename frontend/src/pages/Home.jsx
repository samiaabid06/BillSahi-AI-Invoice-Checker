import { Link } from "react-router-dom";

import { HOME_FOR, useSession } from "../App.jsx";

const STEPS = [
  ["Upload", "Accounts staff add vendor bills as photos or PDFs."],
  ["Check", "AI reads each bill. The system tests its GST, total and history."],
  ["Review", "A senior accountant decides on any bill that looks wrong."],
];

export default function Home() {
  const { user } = useSession();
  const to = user ? HOME_FOR[user.role] : "/login";
  return (
    <div className="home">
      <div className="hero">
        <header>
          <img src="/billsahi-logo-on-dark.svg" alt="BillSahi" width="160" height="44" />
          <Link to={to} className="button outline">{user ? "Open my page" : "Log in"}</Link>
        </header>
        <main>
          <div className="hero-words">
            <h1>Check every bill before you pay it</h1>
            <p>BillSahi reads vendor invoices from a photo or PDF, checks the GST and total, and warns your accounts team about duplicate or unusual bills.</p>
            <Link to={to} className="button yellow">{user ? "Open my page" : "Log in to start"}</Link>
          </div>
          <svg role="img" aria-label="A paper invoice being read and turned into checked data" viewBox="0 0 560 470">
          <rect x="96" y="46" width="250" height="340" rx="4" fill="#66a3ff" transform="rotate(-9 221 216)" />
          <rect x="84" y="50" width="250" height="340" rx="4" fill="#cce0ff" transform="rotate(-4 209 220)" />
          <rect x="70" y="50" width="256" height="360" rx="4" fill="#ffffff" />
          <rect x="94" y="78" width="104" height="16" rx="2" fill="#003366" />
          <rect x="94" y="104" width="78" height="8" rx="2" fill="#a9bdd3" />
          <rect x="94" y="119" width="92" height="8" rx="2" fill="#a9bdd3" />
          <rect x="242" y="78" width="60" height="10" rx="2" fill="#7d97b3" />
          <rect x="254" y="98" width="48" height="8" rx="2" fill="#a9bdd3" />
          <path d="M94 160H302M94 196H302M94 232H302M94 268H302" stroke="#c9d6e4" strokeWidth="1.5" fill="none" />
          <g fill="#a9bdd3"><rect x="94" y="174" width="92" height="8" rx="2" /><rect x="94" y="210" width="74" height="8" rx="2" /><rect x="94" y="246" width="100" height="8" rx="2" /><rect x="262" y="174" width="40" height="8" rx="2" /><rect x="270" y="210" width="32" height="8" rx="2" /><rect x="258" y="246" width="44" height="8" rx="2" /><rect x="210" y="290" width="36" height="8" rx="2" /><rect x="266" y="290" width="36" height="8" rx="2" /></g>
          <rect x="194" y="318" width="118" height="34" rx="3" fill="#ffcc66" />
          <rect x="206" y="330" width="34" height="10" rx="2" fill="#003366" />
          <rect x="254" y="330" width="48" height="10" rx="2" fill="#003366" />
          <rect x="84" y="70" width="124" height="66" rx="3" fill="none" stroke="#007acc" strokeWidth="3" />
          <path d="M208 103H372" stroke="#007acc" strokeWidth="3" fill="none" />
          <path d="M312 335H372" stroke="#ffcc66" strokeWidth="3" fill="none" />
          <g>
          <rect x="372" y="66" width="176" height="74" rx="5" fill="#ffffff" />
          <text x="388" y="94" fontSize="14" fill="#4a5b70">Vendor</text><text x="388" y="120" fontSize="17" fontWeight="600" fill="#14213a">ABC Traders</text>
          <rect x="372" y="182" width="176" height="74" rx="5" fill="#ffffff" />
          <text x="388" y="210" fontSize="14" fill="#4a5b70">GST</text><text x="388" y="236" fontSize="17" fontWeight="600" fill="#14213a">₹1,800</text>
          <rect x="372" y="298" width="176" height="74" rx="5" fill="#ffffff" />
          <text x="388" y="326" fontSize="14" fill="#4a5b70">Total</text><text x="388" y="352" fontSize="17" fontWeight="600" fill="#14213a">₹11,800</text>
          </g>
          <path d="M302 294H338V219H372" stroke="#007acc" strokeWidth="3" fill="none" />
          <g fill="#00509e"><circle cx="522" cy="103" r="13" /><circle cx="522" cy="219" r="13" /><circle cx="522" cy="335" r="13" /></g>
          <path d="M516 103l4 5 8-9M516 219l4 5 8-9M516 335l4 5 8-9" stroke="#ffffff" strokeWidth="2.5" fill="none" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </main>
      </div>
      <section className="steps">
        <h2>From paper bill to safe payment</h2>
        <div>
          {STEPS.map(([name, text]) => <div key={name}><h3>{name}</h3><p>{text}</p></div>)}
        </div>
      </section>
    </div>
  );
}
