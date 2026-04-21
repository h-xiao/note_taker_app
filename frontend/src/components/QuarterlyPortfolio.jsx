import { useEffect, useMemo, useState } from "react";
import {
  generateQuarterlySummary,
  getCompanies,
  getQuarterlyView
} from "../api";

function sentimentClass(sentiment) {
  if (sentiment === "positive") return "sentiment-positive";
  if (sentiment === "negative") return "sentiment-negative";
  return "sentiment-neutral";
}

function getCurrentQuarter() {
  const month = new Date().getMonth() + 1;
  return Math.ceil(month / 3);
}

function isLongNoteContent(value) {
  if (!value) return false;
  if (value.length > 260) return true;
  return value.split(/\r?\n/).length > 4;
}

export default function QuarterlyPortfolio() {
  const [companies, setCompanies] = useState([]);
  const [year, setYear] = useState(new Date().getFullYear());
  const [quarter, setQuarter] = useState(getCurrentQuarter());
  const [companyId, setCompanyId] = useState("");
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [data, setData] = useState(null);
  const [expandedNoteContentById, setExpandedNoteContentById] = useState({});

  useEffect(() => {
    void loadCompanies();
  }, []);

  const selectedCompanyName = useMemo(() => {
    const found = companies.find((company) => String(company.id) === String(companyId));
    return found?.name || "";
  }, [companies, companyId]);

  async function loadCompanies() {
    try {
      const items = await getCompanies("portfolio");
      setCompanies(items || []);
      if (items?.length > 0) {
        setCompanyId(String(items[0].id));
      }
    } catch (err) {
      setError(err.message || "Failed to load portfolio companies.");
    }
  }

  async function loadQuarterly() {
    if (!companyId) return;
    setLoading(true);
    setError("");
    setMessage("");
    try {
      const result = await getQuarterlyView(year, quarter, companyId);
      setData(result);
    } catch (err) {
      setError(err.message || "Failed to load quarterly view.");
    } finally {
      setLoading(false);
    }
  }

  async function runGenerate() {
    if (!companyId) return;
    setGenerating(true);
    setError("");
    setMessage("");
    try {
      const result = await generateQuarterlySummary(year, quarter, companyId);
      setData((prev) => ({
        ...(prev || {}),
        company_id: Number(companyId),
        company_name: selectedCompanyName,
        year,
        quarter,
        notes: prev?.notes || [],
        summary: result.summary
      }));
      setMessage(`Summary generated using ${result.notes_used} notes.`);
    } catch (err) {
      setError(err.message || "Failed to generate quarterly summary.");
    } finally {
      setGenerating(false);
    }
  }

  function toggleNoteContent(noteId) {
    setExpandedNoteContentById((prev) => ({ ...prev, [noteId]: !prev[noteId] }));
  }

  return (
    <section className="tab-content">
      <div className="card panel">
        <div className="panel-header">
          <h3>Quarterly Portfolio View</h3>
        </div>

        <div className="control-bar control-bar-quarterly">
          <label>
            Year
            <input
              type="number"
              min="2000"
              max="2100"
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
            />
          </label>
          <label>
            Quarter
            <select value={quarter} onChange={(e) => setQuarter(Number(e.target.value))}>
              <option value={1}>Q1</option>
              <option value={2}>Q2</option>
              <option value={3}>Q3</option>
              <option value={4}>Q4</option>
            </select>
          </label>
          <label>
            Portfolio Company
            <select value={companyId} onChange={(e) => setCompanyId(e.target.value)}>
              {companies.length === 0 ? <option value="">No companies</option> : null}
              {companies.map((company) => (
                <option key={company.id} value={company.id}>
                  {company.name}
                </option>
              ))}
            </select>
          </label>
          <div className="control-actions">
            <button type="button" onClick={loadQuarterly} disabled={!companyId || loading}>
              Load Quarter
            </button>
            <button type="button" onClick={runGenerate} disabled={!companyId || generating}>
              {generating ? "Generating..." : "Generate Summary"}
            </button>
          </div>
        </div>

        <div className="panel-body">
          {error ? <p className="error">{error}</p> : null}
          {message ? <p className="success">{message}</p> : null}

          {loading ? <p>Loading quarterly notes...</p> : null}

          {data ? (
            <>
              <p className="muted">
                {data.company_name} | Q{data.quarter} {data.year}
              </p>

              <div className="grid-two">
                <div className="card nested">
                  <h4>Portfolio Notes ({data.notes.length})</h4>
                  {data.notes.length === 0 ? <p>No notes found for this quarter.</p> : null}
                  <div className="note-list">
                    {data.notes.map((note) => {
                      const contentExpanded = Boolean(expandedNoteContentById[note.id]);
                      const canToggleContent = isLongNoteContent(note.content);
                      return (
                        <article className="note-item" key={note.id}>
                          <header>
                            <strong>
                              #{note.id} | {note.note_date}
                            </strong>
                            <div className="inline-tags">
                              <span>{note.user_display_name}</span>
                              {note.include_in_weekly_agenda ? <span>weekly agenda</span> : null}
                            </div>
                          </header>
                          <p
                            className={[
                              "note-content",
                              canToggleContent && !contentExpanded ? "note-content--clamped" : ""
                            ]
                              .filter(Boolean)
                              .join(" ")}
                          >
                            {note.content}
                          </p>
                          {canToggleContent ? (
                            <button
                              type="button"
                              className="secondary note-preview-toggle"
                              onClick={() => toggleNoteContent(note.id)}
                            >
                              {contentExpanded ? "Show less" : "Show more"}
                            </button>
                          ) : null}
                        </article>
                      );
                    })}
                  </div>
                </div>

                <div className="card nested">
                  <h4>Quarterly AI Summary</h4>
                  {!data.summary ? (
                    <p>No summary generated yet. Click Generate Summary.</p>
                  ) : (
                    <>
                      <p className={`pill ${sentimentClass(data.summary.sentiment)}`}>
                        Sentiment: {data.summary.sentiment}
                      </p>
                      <p>{data.summary.summary_text}</p>

                      <h5>Key Themes</h5>
                      {data.summary.themes.length === 0 ? (
                        <p className="muted">No themes returned.</p>
                      ) : (
                        <ul>
                          {data.summary.themes.map((theme) => (
                            <li key={theme}>{theme}</li>
                          ))}
                        </ul>
                      )}

                      <h5>Risks / Developments</h5>
                      {data.summary.risks.length === 0 ? (
                        <p className="muted">No risks returned.</p>
                      ) : (
                        <ul>
                          {data.summary.risks.map((risk) => (
                            <li key={risk}>{risk}</li>
                          ))}
                        </ul>
                      )}

                      <p className="muted">
                        Generated at {new Date(data.summary.generated_at).toLocaleString()} using{" "}
                        {data.summary.model_name}
                      </p>
                    </>
                  )}
                </div>
              </div>
            </>
          ) : (
            <div className="empty-state">
              <p>Choose a company and quarter, then click Load Quarter.</p>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
