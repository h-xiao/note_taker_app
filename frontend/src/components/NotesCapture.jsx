import { useEffect, useMemo, useState } from "react";
import {
  archiveNote,
  createNote,
  getCompanies,
  getNoteHistory,
  getNotes,
  unarchiveNote,
  updateNote,
  uploadTextNote
} from "../api";
import CompanyCombobox from "./CompanyCombobox";

const COMPANY_CATEGORIES = new Set(["deal_pipeline", "portfolio"]);

const emptyManualForm = {
  category: "weekly_generic",
  note_date: new Date().toISOString().slice(0, 10),
  user_display_name: "",
  include_in_weekly_agenda: true,
  content: ""
};

const emptyFilters = {
  category: "",
  search: "",
  user_name: "",
  start_date: "",
  end_date: "",
  note_status: "active"
};

function createEmptyCompanyPicker() {
  return {
    inputValue: "",
    selectedCompany: null,
    isNew: false
  };
}

function isCompanyCategory(category) {
  return COMPANY_CATEGORIES.has(category);
}

function normalizeText(value) {
  return (value || "").trim().toLowerCase();
}

function categoryLabel(value) {
  if (value === "weekly_generic") return "Weekly Generic";
  if (value === "deal_pipeline") return "Deal Pipeline";
  if (value === "portfolio") return "Portfolio";
  return value;
}

function fieldLabel(value) {
  if (value === "note_date") return "Date";
  if (value === "content") return "Content";
  if (value === "include_in_weekly_agenda") return "Include In Weekly Agenda";
  if (value === "user_id") return "Note User";
  if (value === "company_id") return "Company";
  if (value === "source_type") return "Source Type";
  if (value === "category") return "Category";
  return value;
}

function formatAuditValue(field, value) {
  if (value === null || value === undefined || value === "") return "Empty";
  if (field === "include_in_weekly_agenda") return value ? "Yes" : "No";
  return String(value);
}

function isLongNoteContent(value) {
  if (!value) return false;
  if (value.length > 260) return true;
  return value.split(/\r?\n/).length > 4;
}

const DIFF_TOKEN_LIMIT = 1800;

function tokenizeDiffText(value) {
  if (!value) return [];
  return value.split(/(\s+)/).filter((token) => token.length > 0);
}

function mergeDiffSegments(segments) {
  const merged = [];
  for (const segment of segments) {
    if (!segment.text) continue;
    const previous = merged[merged.length - 1];
    if (previous && previous.type === segment.type) {
      previous.text += segment.text;
      continue;
    }
    merged.push({ ...segment });
  }
  return merged;
}

function buildPrefixSuffixDiff(oldText, newText) {
  const left = String(oldText ?? "");
  const right = String(newText ?? "");
  const minLength = Math.min(left.length, right.length);
  let prefix = 0;

  while (prefix < minLength && left[prefix] === right[prefix]) {
    prefix += 1;
  }

  let leftEnd = left.length - 1;
  let rightEnd = right.length - 1;

  while (leftEnd >= prefix && rightEnd >= prefix && left[leftEnd] === right[rightEnd]) {
    leftEnd -= 1;
    rightEnd -= 1;
  }

  const segments = [];
  const leading = left.slice(0, prefix);
  const removed = left.slice(prefix, leftEnd + 1);
  const added = right.slice(prefix, rightEnd + 1);
  const trailing = left.slice(leftEnd + 1);

  if (leading) segments.push({ type: "same", text: leading });
  if (removed) segments.push({ type: "removed", text: removed });
  if (added) segments.push({ type: "added", text: added });
  if (trailing) segments.push({ type: "same", text: trailing });

  if (segments.length === 0) {
    return [{ type: "same", text: "" }];
  }

  return segments;
}

function buildTextDiffSegments(oldText, newText) {
  const left = String(oldText ?? "");
  const right = String(newText ?? "");

  const leftTokens = tokenizeDiffText(left);
  const rightTokens = tokenizeDiffText(right);

  if (leftTokens.length + rightTokens.length > DIFF_TOKEN_LIMIT) {
    return buildPrefixSuffixDiff(left, right);
  }

  const rows = leftTokens.length + 1;
  const cols = rightTokens.length + 1;
  const lcs = Array.from({ length: rows }, () => new Uint16Array(cols));

  for (let rowIndex = 1; rowIndex < rows; rowIndex += 1) {
    for (let colIndex = 1; colIndex < cols; colIndex += 1) {
      if (leftTokens[rowIndex - 1] === rightTokens[colIndex - 1]) {
        lcs[rowIndex][colIndex] = lcs[rowIndex - 1][colIndex - 1] + 1;
      } else {
        lcs[rowIndex][colIndex] = Math.max(lcs[rowIndex - 1][colIndex], lcs[rowIndex][colIndex - 1]);
      }
    }
  }

  const reversed = [];
  let rowIndex = leftTokens.length;
  let colIndex = rightTokens.length;

  while (rowIndex > 0 && colIndex > 0) {
    if (leftTokens[rowIndex - 1] === rightTokens[colIndex - 1]) {
      reversed.push({ type: "same", text: leftTokens[rowIndex - 1] });
      rowIndex -= 1;
      colIndex -= 1;
      continue;
    }

    if (lcs[rowIndex - 1][colIndex] >= lcs[rowIndex][colIndex - 1]) {
      reversed.push({ type: "removed", text: leftTokens[rowIndex - 1] });
      rowIndex -= 1;
    } else {
      reversed.push({ type: "added", text: rightTokens[colIndex - 1] });
      colIndex -= 1;
    }
  }

  while (rowIndex > 0) {
    reversed.push({ type: "removed", text: leftTokens[rowIndex - 1] });
    rowIndex -= 1;
  }

  while (colIndex > 0) {
    reversed.push({ type: "added", text: rightTokens[colIndex - 1] });
    colIndex -= 1;
  }

  return mergeDiffSegments(reversed.reverse());
}

function renderDiffPane(segments, pane) {
  const visibleSegments = (segments || []).filter((segment) =>
    pane === "before" ? segment.type !== "added" : segment.type !== "removed"
  );

  if (!visibleSegments.length || !visibleSegments.some((segment) => segment.text)) {
    return <div className="history-diff-text history-diff-empty">Empty</div>;
  }

  return (
    <div className="history-diff-text">
      {visibleSegments.map((segment, index) => {
        let className = "diff-token";
        if (segment.type === "removed") className += " diff-token-removed";
        if (segment.type === "added") className += " diff-token-added";
        return (
          <span key={`${pane}-${index}`} className={className}>
            {segment.text}
          </span>
        );
      })}
    </div>
  );
}

function resolveCompanyPayload(category, picker, companies) {
  if (!isCompanyCategory(category)) {
    return { company_id: null, company_name: null };
  }

  if (picker.selectedCompany) {
    return { company_id: Number(picker.selectedCompany.id), company_name: null };
  }

  const typedValue = (picker.inputValue || "").trim();
  if (!typedValue) {
    return { company_id: null, company_name: null };
  }

  const exactMatch = companies.find(
    (company) => normalizeText(company.name) === normalizeText(typedValue)
  );
  if (exactMatch) {
    return { company_id: Number(exactMatch.id), company_name: null };
  }

  return { company_id: null, company_name: typedValue };
}

export default function NotesCapture() {
  const [manualForm, setManualForm] = useState(emptyManualForm);
  const [manualFile, setManualFile] = useState(null);
  const [manualFileInputKey, setManualFileInputKey] = useState(0);
  const [manualCompanyPicker, setManualCompanyPicker] = useState(createEmptyCompanyPicker);
  const [companiesByType, setCompaniesByType] = useState({
    deal_pipeline: [],
    portfolio: []
  });
  const [companyLookupLoading, setCompanyLookupLoading] = useState({
    deal_pipeline: false,
    portfolio: false
  });
  const [companyLookupError, setCompanyLookupError] = useState({
    deal_pipeline: "",
    portfolio: ""
  });
  const [loadedCompanyTypes, setLoadedCompanyTypes] = useState({
    deal_pipeline: false,
    portfolio: false
  });
  const [filters, setFilters] = useState(emptyFilters);
  const [notes, setNotes] = useState([]);
  const [editingId, setEditingId] = useState(null);
  const [editingPayload, setEditingPayload] = useState({
    content: "",
    note_date: "",
    include_in_weekly_agenda: false,
    edited_by_display_name: ""
  });
  const [lastEditorName, setLastEditorName] = useState("");
  const [expandedHistoryByNoteId, setExpandedHistoryByNoteId] = useState({});
  const [historyByNoteId, setHistoryByNoteId] = useState({});
  const [expandedNoteContentById, setExpandedNoteContentById] = useState({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const manualCompanyType = isCompanyCategory(manualForm.category) ? manualForm.category : null;
  const manualCompanies = manualCompanyType ? companiesByType[manualCompanyType] : [];
  const manualCompanyPayload = useMemo(
    () => resolveCompanyPayload(manualForm.category, manualCompanyPicker, manualCompanies),
    [manualCompanies, manualCompanyPicker, manualForm.category]
  );

  const canCreateManual = useMemo(() => {
    if (!manualForm.user_display_name.trim()) return false;
    if (!manualForm.content.trim() && !manualFile) return false;
    if (!isCompanyCategory(manualForm.category)) return true;
    return Boolean(manualCompanyPayload.company_id || manualCompanyPayload.company_name);
  }, [manualCompanyPayload, manualForm.category, manualForm.content, manualForm.user_display_name, manualFile]);

  useEffect(() => {
    void refreshNotes();
  }, []);

  useEffect(() => {
    if (manualCompanyType) {
      void ensureCompanyTypeLoaded(manualCompanyType);
    }
  }, [manualCompanyType]);

  async function ensureCompanyTypeLoaded(companyType, { force = false } = {}) {
    if (!companyType) return [];

    if (!force && (loadedCompanyTypes[companyType] || companyLookupLoading[companyType])) {
      return companiesByType[companyType] || [];
    }

    setCompanyLookupLoading((prev) => ({ ...prev, [companyType]: true }));
    setCompanyLookupError((prev) => ({ ...prev, [companyType]: "" }));

    try {
      const companies = (await getCompanies(companyType)) || [];
      setCompaniesByType((prev) => ({ ...prev, [companyType]: companies }));
      setLoadedCompanyTypes((prev) => ({ ...prev, [companyType]: true }));
      return companies;
    } catch (err) {
      setCompanyLookupError((prev) => ({
        ...prev,
        [companyType]: err.message || "Failed to load companies."
      }));
      setLoadedCompanyTypes((prev) => ({ ...prev, [companyType]: false }));
      return [];
    } finally {
      setCompanyLookupLoading((prev) => ({ ...prev, [companyType]: false }));
    }
  }

  function syncPickerAfterRefresh(setPicker, companyName, refreshedCompanies) {
    const matched = refreshedCompanies.find(
      (company) => normalizeText(company.name) === normalizeText(companyName)
    );
    if (!matched) return;
    setPicker({
      inputValue: matched.name,
      selectedCompany: matched,
      isNew: false
    });
  }

  function resetMessages() {
    setError("");
    setMessage("");
  }

  async function refreshNotes() {
    setLoading(true);
    setError("");
    try {
      const data = await getNotes(filters);
      setNotes(data || []);
    } catch (err) {
      setError(err.message || "Failed to load notes.");
    } finally {
      setLoading(false);
    }
  }

  function handleManualCategoryChange(nextCategory) {
    setManualForm((prev) => ({ ...prev, category: nextCategory }));
    setManualCompanyPicker(createEmptyCompanyPicker());
  }

  async function submitManual(event) {
    event.preventDefault();
    resetMessages();

    if (!manualForm.content.trim() && !manualFile) {
      setError("Please add note content or upload a file.");
      return;
    }

    if (
      isCompanyCategory(manualForm.category) &&
      !manualCompanyPayload.company_id &&
      !manualCompanyPayload.company_name
    ) {
      setError("Please choose a company or add a new one.");
      return;
    }

    try {
      if (manualFile) {
        const formData = new FormData();
        formData.set("category", manualForm.category);
        formData.set("note_date", manualForm.note_date);
        formData.set("user_display_name", manualForm.user_display_name.trim());
        formData.set(
          "include_in_weekly_agenda",
          String(Boolean(manualForm.include_in_weekly_agenda))
        );

        if (manualCompanyPayload.company_id) {
          formData.set("company_id", String(manualCompanyPayload.company_id));
        } else if (manualCompanyPayload.company_name) {
          formData.set("company_name", manualCompanyPayload.company_name);
        }

        if (manualForm.content.trim()) {
          formData.set("text_content", manualForm.content.trim());
        }
        formData.set("file", manualFile);
        await uploadTextNote(formData);
      } else {
        await createNote({
          ...manualForm,
          company_id: manualCompanyPayload.company_id,
          company_name: manualCompanyPayload.company_name
        });
      }

      if (manualCompanyType) {
        const refreshed = await ensureCompanyTypeLoaded(manualCompanyType, { force: true });
        if (manualCompanyPayload.company_name) {
          syncPickerAfterRefresh(setManualCompanyPicker, manualCompanyPayload.company_name, refreshed);
        }
      }

      setMessage("Note created.");
      setManualForm((prev) => ({ ...prev, content: "" }));
      setManualFile(null);
      setManualFileInputKey((prev) => prev + 1);
      await refreshNotes();
    } catch (err) {
      setError(err.message || "Failed to create note.");
    }
  }

  async function loadHistory(noteId) {
    setHistoryByNoteId((prev) => ({
      ...prev,
      [noteId]: {
        ...(prev[noteId] || {}),
        loading: true,
        error: ""
      }
    }));
    try {
      const items = await getNoteHistory(noteId);
      setHistoryByNoteId((prev) => ({
        ...prev,
        [noteId]: {
          loading: false,
          loaded: true,
          error: "",
          items: items || []
        }
      }));
    } catch (err) {
      setHistoryByNoteId((prev) => ({
        ...prev,
        [noteId]: {
          loading: false,
          loaded: false,
          error: err.message || "Failed to load history.",
          items: []
        }
      }));
    }
  }

  function toggleHistory(noteId) {
    const currentlyOpen = Boolean(expandedHistoryByNoteId[noteId]);
    const nextOpen = !currentlyOpen;
    setExpandedHistoryByNoteId((prev) => ({ ...prev, [noteId]: nextOpen }));
    if (!nextOpen) return;
    const state = historyByNoteId[noteId];
    if (!state?.loaded && !state?.loading) {
      void loadHistory(noteId);
    }
  }

  function hasEditChanges(note) {
    return (
      editingPayload.content !== note.content ||
      editingPayload.note_date !== note.note_date ||
      Boolean(editingPayload.include_in_weekly_agenda) !== Boolean(note.include_in_weekly_agenda)
    );
  }

  function startEdit(note) {
    if (note.is_archived) return;
    setEditingId(note.id);
    setEditingPayload({
      content: note.content,
      note_date: note.note_date,
      include_in_weekly_agenda: note.include_in_weekly_agenda,
      edited_by_display_name: lastEditorName
    });
  }

  async function saveEdit(note) {
    resetMessages();
    const editedBy = editingPayload.edited_by_display_name.trim();
    if (!editedBy) {
      setError("Edited by is required.");
      return;
    }
    if (!hasEditChanges(note)) {
      setError("No changes detected.");
      return;
    }

    try {
      await updateNote(note.id, {
        content: editingPayload.content,
        note_date: editingPayload.note_date,
        include_in_weekly_agenda: Boolean(editingPayload.include_in_weekly_agenda),
        edited_by_display_name: editedBy
      });
      setLastEditorName(editedBy);
      setMessage(`Note ${note.id} updated.`);
      setEditingId(null);
      setHistoryByNoteId((prev) => {
        const next = { ...prev };
        delete next[note.id];
        return next;
      });
      await refreshNotes();
    } catch (err) {
      setError(err.message || "Failed to update note.");
    }
  }

  async function archiveNoteById(noteId) {
    if (!window.confirm(`Archive note ${noteId}?`)) return;
    resetMessages();
    try {
      await archiveNote(noteId);
      setMessage(`Note ${noteId} archived.`);
      await refreshNotes();
    } catch (err) {
      setError(err.message || "Failed to archive note.");
    }
  }

  async function unarchiveNoteById(noteId) {
    if (!window.confirm(`Unarchive note ${noteId}?`)) return;
    resetMessages();
    try {
      await unarchiveNote(noteId);
      setMessage(`Note ${noteId} unarchived.`);
      await refreshNotes();
    } catch (err) {
      setError(err.message || "Failed to unarchive note.");
    }
  }

  function toggleNoteContent(noteId) {
    setExpandedNoteContentById((prev) => ({ ...prev, [noteId]: !prev[noteId] }));
  }

  return (
    <section className="tab-content">
      <div className="split-layout notes-split-layout">
        <div className="split-pane split-pane-sticky">
          <form className="card panel compact-form-card" onSubmit={submitManual}>
            <div className="panel-header">
              <h3>Create Note</h3>
            </div>
            <div className="panel-body compact-form compact-form-single-column">
              <label>
                User
                <input
                  value={manualForm.user_display_name}
                  onChange={(event) =>
                    setManualForm((prev) => ({ ...prev, user_display_name: event.target.value }))
                  }
                  placeholder="e.g., Hanna"
                  required
                />
              </label>

              <label>
                Category
                <select
                  value={manualForm.category}
                  onChange={(event) => handleManualCategoryChange(event.target.value)}
                >
                  <option value="weekly_generic">Weekly Generic</option>
                  <option value="deal_pipeline">Deal Pipeline</option>
                  <option value="portfolio">Portfolio</option>
                </select>
              </label>

              {manualCompanyType ? (
                <div className="field-group">
                  <label htmlFor="manual-company-input">Company</label>
                  <CompanyCombobox
                    idPrefix="manual-company"
                    value={manualCompanyPicker}
                    onChange={setManualCompanyPicker}
                    companies={manualCompanies}
                    loading={companyLookupLoading[manualCompanyType]}
                    error={companyLookupError[manualCompanyType]}
                    placeholder="Search company or type to add..."
                  />
                </div>
              ) : null}

              <label>
                Date
                <input
                  type="date"
                  value={manualForm.note_date}
                  onChange={(event) =>
                    setManualForm((prev) => ({ ...prev, note_date: event.target.value }))
                  }
                  required
                />
              </label>

              <label>
                Upload file (.txt, .md, .docx, .pdf)
                <input
                  key={manualFileInputKey}
                  type="file"
                  accept=".txt,.md,.docx,.pdf,text/plain,text/markdown,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/pdf"
                  onChange={(event) => setManualFile(event.target.files?.[0] || null)}
                />
              </label>

              <label className="checkbox-row inline-option">
                <input
                  type="checkbox"
                  checked={manualForm.include_in_weekly_agenda}
                  onChange={(event) =>
                    setManualForm((prev) => ({
                      ...prev,
                      include_in_weekly_agenda: event.target.checked
                    }))
                  }
                />
                Include in Weekly Agenda
              </label>

              <label className="content-field">
                Content
                <textarea
                  rows={6}
                  value={manualForm.content}
                  onChange={(event) =>
                    setManualForm((prev) => ({ ...prev, content: event.target.value }))
                  }
                  placeholder="Write your note or leave empty if uploading a file..."
                />
              </label>

              <div className="control-actions">
                <button type="submit" disabled={!canCreateManual}>
                  Save Note
                </button>
              </div>
            </div>
          </form>
        </div>

        <div className="split-pane">
          <div className="card panel notes-results-panel">
            <div className="panel-header">
              <h3>Search and Manage Notes</h3>
            </div>

            <div className="panel-body notes-results-body">
              <div className="control-bar control-bar-notes">
                <label>
                  Search
                  <input
                    value={filters.search}
                    onChange={(event) => setFilters((prev) => ({ ...prev, search: event.target.value }))}
                    placeholder="Keyword in note"
                  />
                </label>
                <label>
                  Category
                  <select
                    value={filters.category}
                    onChange={(event) => setFilters((prev) => ({ ...prev, category: event.target.value }))}
                  >
                    <option value="">All</option>
                    <option value="weekly_generic">Weekly Generic</option>
                    <option value="deal_pipeline">Deal Pipeline</option>
                    <option value="portfolio">Portfolio</option>
                  </select>
                </label>
                <label>
                  User
                  <input
                    value={filters.user_name}
                    onChange={(event) => setFilters((prev) => ({ ...prev, user_name: event.target.value }))}
                    placeholder="Filter by user"
                  />
                </label>
                <label>
                  Start date
                  <input
                    type="date"
                    value={filters.start_date}
                    onChange={(event) => setFilters((prev) => ({ ...prev, start_date: event.target.value }))}
                  />
                </label>
                <label>
                  End date
                  <input
                    type="date"
                    value={filters.end_date}
                    onChange={(event) => setFilters((prev) => ({ ...prev, end_date: event.target.value }))}
                  />
                </label>
                <label>
                  Status
                  <select
                    value={filters.note_status}
                    onChange={(event) =>
                      setFilters((prev) => ({
                        ...prev,
                        note_status: event.target.value
                      }))
                    }
                  >
                    <option value="active">Active</option>
                    <option value="archived">Archived</option>
                    <option value="all">All</option>
                  </select>
                </label>
              </div>
              <div className="control-actions control-actions-below">
                <button type="button" onClick={refreshNotes}>
                  Apply Filters
                </button>
                <button
                  type="button"
                  className="secondary"
                  onClick={() => {
                    setFilters(emptyFilters);
                    setTimeout(() => void refreshNotes(), 0);
                  }}
                >
                  Clear
                </button>
              </div>

              {error ? <p className="error">{error}</p> : null}
              {message ? <p className="success">{message}</p> : null}
              {loading ? <p>Loading notes...</p> : null}
              {!loading && notes.length === 0 ? <p>No notes found.</p> : null}

              <div className="note-list note-list-compact notes-results-list">
                {notes.map((note) => {
                  const contentExpanded = Boolean(expandedNoteContentById[note.id]);
                  const canToggleContent = isLongNoteContent(note.content);
                  return (
                    <article key={note.id} className="note-item">
                      <header>
                        <div>
                          <strong>#{note.id}</strong> {categoryLabel(note.category)} | {note.note_date}
                        </div>
                        <div className="inline-tags">
                          {note.company_name ? <span>{note.company_name}</span> : null}
                          <span>{note.user_display_name}</span>
                          {note.include_in_weekly_agenda ? <span>weekly agenda</span> : null}
                          {note.is_archived ? <span>archived</span> : null}
                        </div>
                      </header>

                      {editingId === note.id ? (
                        <div className="edit-form">
                          <label>
                            Date
                            <input
                              type="date"
                              value={editingPayload.note_date}
                              onChange={(event) =>
                                setEditingPayload((prev) => ({ ...prev, note_date: event.target.value }))
                              }
                            />
                          </label>
                          <label className="checkbox-row">
                            <input
                              type="checkbox"
                              checked={editingPayload.include_in_weekly_agenda}
                              onChange={(event) =>
                                setEditingPayload((prev) => ({
                                  ...prev,
                                  include_in_weekly_agenda: event.target.checked
                                }))
                              }
                            />
                            Include in Weekly Agenda
                          </label>
                          <label>
                            Content
                            <textarea
                              rows={5}
                              value={editingPayload.content}
                              onChange={(event) =>
                                setEditingPayload((prev) => ({ ...prev, content: event.target.value }))
                              }
                            />
                          </label>
                          <label>
                            Edited by
                            <input
                              value={editingPayload.edited_by_display_name}
                              onChange={(event) =>
                                setEditingPayload((prev) => ({
                                  ...prev,
                                  edited_by_display_name: event.target.value
                                }))
                              }
                              placeholder="Enter your name"
                            />
                          </label>
                          <div className="note-actions">
                            <button
                              type="button"
                              onClick={() => saveEdit(note)}
                              disabled={
                                !editingPayload.edited_by_display_name.trim() ||
                                !hasEditChanges(note)
                              }
                            >
                              Save
                            </button>
                            <button type="button" className="secondary" onClick={() => setEditingId(null)}>
                              Cancel
                            </button>
                          </div>
                        </div>
                      ) : (
                        <>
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
                        </>
                      )}

                      {editingId !== note.id ? (
                        <div className="note-actions">
                          {!note.is_archived ? (
                            <button type="button" className="secondary" onClick={() => startEdit(note)}>
                              Edit
                            </button>
                          ) : null}
                          <button
                            type="button"
                            className="secondary"
                            onClick={() => toggleHistory(note.id)}
                          >
                            {expandedHistoryByNoteId[note.id] ? "Hide History" : "View History"}
                          </button>
                          {note.is_archived ? (
                            <button type="button" className="secondary" onClick={() => unarchiveNoteById(note.id)}>
                              Unarchive
                            </button>
                          ) : (
                            <button type="button" className="danger" onClick={() => archiveNoteById(note.id)}>
                              Archive
                            </button>
                          )}
                        </div>
                      ) : null}

                      {expandedHistoryByNoteId[note.id] ? (
                        <div className="history-panel">
                          {historyByNoteId[note.id]?.loading ? <p className="muted">Loading history...</p> : null}
                          {historyByNoteId[note.id]?.error ? (
                            <p className="error">{historyByNoteId[note.id].error}</p>
                          ) : null}
                          {historyByNoteId[note.id]?.loaded &&
                          (historyByNoteId[note.id].items || []).length === 0 ? (
                            <p className="muted">No edit history yet.</p>
                          ) : null}
                          {(historyByNoteId[note.id]?.items || []).map((entry) => (
                            <article key={entry.id} className="history-entry">
                              <div className="history-entry-header">
                                <strong>{new Date(entry.edited_at).toLocaleString()}</strong>
                                <span className="history-editor">{entry.edited_by_display_name}</span>
                              </div>
                              <ul className="history-change-list">
                                {(entry.changes || []).map((change, index) => {
                                  const isContent = change.field === "content";
                                  if (isContent) {
                                    const oldContent = change.old_value ?? "";
                                    const newContent = change.new_value ?? "";
                                    const diffSegments = buildTextDiffSegments(oldContent, newContent);
                                    return (
                                      <li key={`${entry.id}-content-${index}`}>
                                        <details className="history-content-details">
                                          <summary>
                                            <span className="history-field-pill">{fieldLabel(change.field)}</span>
                                          </summary>
                                          <div className="history-content-diff">
                                            <div>
                                              <strong>Before</strong>
                                              {renderDiffPane(diffSegments, "before")}
                                            </div>
                                            <div>
                                              <strong>After</strong>
                                              {renderDiffPane(diffSegments, "after")}
                                            </div>
                                          </div>
                                        </details>
                                      </li>
                                    );
                                  }
                                  return (
                                    <li key={`${entry.id}-${change.field}-${index}`}>
                                      <span className="history-field-pill">{fieldLabel(change.field)}</span>
                                      <span className="history-change-text">
                                        {formatAuditValue(change.field, change.old_value)}
                                        {" -> "}
                                        {formatAuditValue(change.field, change.new_value)}
                                      </span>
                                    </li>
                                  );
                                })}
                              </ul>
                            </article>
                          ))}
                        </div>
                      ) : null}
                    </article>
                  );
                })}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
