import { useState } from "react";
import ManageCompanies from "./components/ManageCompanies";
import NotesCapture from "./components/NotesCapture";
import QuarterlyPortfolio from "./components/QuarterlyPortfolio";
import WeeklyAgenda from "./components/WeeklyAgenda";

const TABS = [
  { key: "capture", label: "Notes Capture" },
  { key: "weekly", label: "Weekly Agenda" },
  { key: "quarterly", label: "Quarterly Portfolio" },
  { key: "companies", label: "Manage Companies" }
];

export default function App() {
  const [activeTab, setActiveTab] = useState("capture");

  return (
    <div className="app-shell">
      <header className="top-banner">
        <div className="brand-row">
          <div className="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" role="img">
              <rect x="3.5" y="4" width="17" height="16" rx="3" fill="rgba(8, 14, 19, 0.55)" />
              <path d="M7.5 9H13.5" stroke="rgba(217, 246, 236, 0.95)" strokeWidth="1.6" strokeLinecap="round" />
              <path d="M7.5 12H16.5" stroke="rgba(217, 246, 236, 0.95)" strokeWidth="1.6" strokeLinecap="round" />
              <path d="M7.5 15H14.5" stroke="rgba(217, 246, 236, 0.95)" strokeWidth="1.6" strokeLinecap="round" />
              <path d="M16.5 4V8" stroke="rgba(217, 246, 236, 0.95)" strokeWidth="1.5" strokeLinecap="round" />
            </svg>
          </div>
          <div>
            <h1>DealNotes</h1>
            <p>Capture notes, prep weekly agenda, and generate quarterly portfolio insights.</p>
          </div>
        </div>
      </header>

      <nav className="tab-nav" aria-label="Primary">
        {TABS.map((tab) => (
          <button
            key={tab.key}
            className={activeTab === tab.key ? "active" : ""}
            onClick={() => setActiveTab(tab.key)}
            type="button"
          >
            {tab.label}
          </button>
        ))}
      </nav>

      <main>
        {activeTab === "capture" ? <NotesCapture /> : null}
        {activeTab === "weekly" ? <WeeklyAgenda /> : null}
        {activeTab === "quarterly" ? <QuarterlyPortfolio /> : null}
        {activeTab === "companies" ? <ManageCompanies /> : null}
      </main>
    </div>
  );
}
