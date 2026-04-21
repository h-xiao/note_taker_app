import { useEffect, useState } from "react";
import { getWeeklyAgenda } from "../api";

function categoryLabel(value) {
  if (value === "weekly_generic") return "Weekly Generic";
  if (value === "deal_pipeline") return "Deal Pipeline";
  if (value === "portfolio") return "Portfolio";
  return value;
}

function isLongNoteContent(value) {
  if (!value) return false;
  if (value.length > 260) return true;
  return value.split(/\r?\n/).length > 4;
}

export default function WeeklyAgenda() {
  const [groupBy, setGroupBy] = useState("category");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [agenda, setAgenda] = useState(null);
  const [expandedNoteContentById, setExpandedNoteContentById] = useState({});

  useEffect(() => {
    void loadAgenda(groupBy);
  }, [groupBy]);

  async function loadAgenda(nextGroupBy = groupBy) {
    setLoading(true);
    setError("");
    try {
      const data = await getWeeklyAgenda(nextGroupBy);
      setAgenda(data);
    } catch (err) {
      setError(err.message || "Failed to load weekly agenda.");
    } finally {
      setLoading(false);
    }
  }

  function toggleNoteContent(noteId) {
    setExpandedNoteContentById((prev) => ({ ...prev, [noteId]: !prev[noteId] }));
  }

  return (
    <section className="tab-content">
      <div className="card panel">
        <div className="panel-header panel-header-wrap">
          <div>
            <h3>Weekly Agenda (Last 7 Days)</h3>
            {agenda ? (
              <p className="muted">
                Showing flagged notes from {agenda.start_date} to {agenda.end_date}
              </p>
            ) : null}
          </div>
          <div className="control-bar control-bar-inline">
            <label>
              Group by
              <select value={groupBy} onChange={(e) => setGroupBy(e.target.value)}>
                <option value="category">Category</option>
                <option value="user">User</option>
              </select>
            </label>
            <div className="control-actions">
              <button type="button" onClick={() => loadAgenda()}>
                Refresh
              </button>
            </div>
          </div>
        </div>

        {error ? <p className="error">{error}</p> : null}
        {loading ? <p>Loading weekly agenda...</p> : null}
        {!loading && agenda && agenda.groups.length === 0 ? (
          <p>No weekly agenda notes found for this period.</p>
        ) : null}

        {agenda?.groups?.map((group) => (
          <div className="group group-compact" key={group.key}>
            <h4 className="group-title">{groupBy === "category" ? categoryLabel(group.key) : group.key}</h4>
            <div className="note-list">
              {group.notes.map((note) => {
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
                        <span>{categoryLabel(note.category)}</span>
                        {note.company_name ? <span>{note.company_name}</span> : null}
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
        ))}
      </div>
    </section>
  );
}
