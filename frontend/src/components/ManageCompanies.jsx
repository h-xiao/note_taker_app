import { useEffect, useMemo, useState } from "react";
import {
  archiveCompany,
  getCompanies,
  getCompanyUsage,
  unarchiveCompany
} from "../api";

function companyTypeLabel(value) {
  if (value === "deal_pipeline") return "Deal Pipeline";
  if (value === "portfolio") return "Portfolio";
  return value || "";
}

function normalizeText(value) {
  return (value || "").trim().toLowerCase();
}

function buildConflictUsage(error) {
  const detail = error?.detail && typeof error.detail === "object" ? error.detail : null;
  if (!detail) return null;
  return {
    note_count: Number(detail.note_count || 0),
    quarterly_summary_count: Number(detail.quarterly_summary_count || 0),
    has_links: Boolean(detail.has_links)
  };
}

function createArchiveModalState() {
  return {
    open: false,
    company: null,
    usage: null,
    loadingUsage: false,
    submitting: false,
    error: ""
  };
}

export default function ManageCompanies() {
  const [companies, setCompanies] = useState([]);
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [nameFilter, setNameFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("active");
  const [archiveModal, setArchiveModal] = useState(createArchiveModalState);

  useEffect(() => {
    void loadCompanies();
  }, []);

  const filteredCompanies = useMemo(() => {
    const query = normalizeText(nameFilter);
    return companies.filter((company) => {
      if (typeFilter && company.company_type !== typeFilter) return false;
      if (statusFilter === "active" && company.is_archived) return false;
      if (statusFilter === "archived" && !company.is_archived) return false;
      if (query && !normalizeText(company.name).includes(query)) return false;
      return true;
    });
  }, [companies, nameFilter, statusFilter, typeFilter]);

  function clearNotices() {
    setError("");
    setMessage("");
  }

  async function loadCompanies() {
    setLoading(true);
    setError("");
    try {
      const data = await getCompanies("", { includeArchived: true });
      setCompanies(data || []);
    } catch (err) {
      setError(err.message || "Failed to load companies.");
    } finally {
      setLoading(false);
    }
  }

  async function beginArchive(company) {
    clearNotices();
    setArchiveModal({
      open: true,
      company,
      usage: null,
      loadingUsage: true,
      submitting: false,
      error: ""
    });

    try {
      const usage = await getCompanyUsage(company.id);
      setArchiveModal((prev) => {
        if (!prev.open || !prev.company || prev.company.id !== company.id) return prev;
        return { ...prev, usage, loadingUsage: false };
      });
    } catch (err) {
      setArchiveModal((prev) => {
        if (!prev.open || !prev.company || prev.company.id !== company.id) return prev;
        return { ...prev, loadingUsage: false, error: err.message || "Failed to load usage." };
      });
    }
  }

  function closeArchiveModal() {
    setArchiveModal((prev) => (prev.submitting ? prev : createArchiveModalState()));
  }

  async function confirmArchive() {
    const company = archiveModal.company;
    if (!company) return;

    setArchiveModal((prev) => ({ ...prev, submitting: true, error: "" }));
    try {
      const hasLinks = Boolean(archiveModal.usage?.has_links);
      await archiveCompany(company.id, hasLinks);
      setArchiveModal(createArchiveModalState());
      setMessage(`Archived "${company.name}".`);
      await loadCompanies();
    } catch (err) {
      if (err.status === 409) {
        const usage = buildConflictUsage(err);
        setArchiveModal((prev) => ({
          ...prev,
          submitting: false,
          usage: usage || prev.usage,
          error: err.message || "Company has linked records and requires confirmation."
        }));
        return;
      }
      setArchiveModal((prev) => ({
        ...prev,
        submitting: false,
        error: err.message || "Failed to archive company."
      }));
    }
  }

  async function handleUnarchive(company) {
    clearNotices();
    setBusyId(company.id);
    try {
      await unarchiveCompany(company.id);
      setMessage(`Unarchived "${company.name}".`);
      await loadCompanies();
    } catch (err) {
      setError(err.message || "Failed to unarchive company.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className="tab-content">
      <div className="card panel">
        <div className="panel-header panel-header-wrap">
          <div>
            <h3>Manage Companies</h3>
            <p className="muted">
              Archive hides a company from note-entry pickers while keeping historical notes and summaries.
            </p>
          </div>
          <div className="control-actions">
            <button type="button" className="secondary" onClick={loadCompanies} disabled={loading}>
              {loading ? "Refreshing..." : "Refresh"}
            </button>
          </div>
        </div>

        <div className="control-bar manage-filters">
          <label>
            Search name
            <input
              value={nameFilter}
              onChange={(event) => setNameFilter(event.target.value)}
              placeholder="Filter by company name"
            />
          </label>
          <label>
            Company type
            <select value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)}>
              <option value="">All types</option>
              <option value="deal_pipeline">Deal Pipeline</option>
              <option value="portfolio">Portfolio</option>
            </select>
          </label>
          <label>
            Status
            <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
              <option value="active">Active</option>
              <option value="archived">Archived</option>
              <option value="all">All</option>
            </select>
          </label>
        </div>

        {error ? <p className="error">{error}</p> : null}
        {message ? <p className="success">{message}</p> : null}
        {loading ? <p>Loading companies...</p> : null}
        {!loading && filteredCompanies.length === 0 ? (
          <p className="muted">No companies match the current filters.</p>
        ) : null}

        {!loading && filteredCompanies.length > 0 ? (
          <div className="company-table-wrap">
            <table className="company-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Type</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredCompanies.map((company) => (
                  <tr key={company.id} className={company.is_archived ? "company-row-archived" : ""}>
                    <td>{company.name}</td>
                    <td>{companyTypeLabel(company.company_type)}</td>
                    <td>
                      <span
                        className={`status-badge ${
                          company.is_archived ? "status-archived" : "status-active"
                        }`}
                      >
                        {company.is_archived ? "Archived" : "Active"}
                      </span>
                    </td>
                    <td>
                      {company.is_archived ? (
                        <button
                          type="button"
                          className="secondary"
                          disabled={busyId === company.id}
                          onClick={() => void handleUnarchive(company)}
                        >
                          {busyId === company.id ? "Restoring..." : "Unarchive"}
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="danger"
                          disabled={busyId === company.id}
                          onClick={() => void beginArchive(company)}
                        >
                          Delete
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>

      {archiveModal.open ? (
        <div className="modal-backdrop" role="presentation" onClick={closeArchiveModal}>
          <div
            className="modal-card"
            role="dialog"
            aria-modal="true"
            aria-labelledby="archive-company-title"
            onClick={(event) => event.stopPropagation()}
          >
            <h4 id="archive-company-title">Archive Company</h4>
            <p>
              Archive <strong>{archiveModal.company?.name}</strong>? This removes it from note-entry company
              pickers but preserves historical notes and summaries.
            </p>

            {archiveModal.loadingUsage ? <p>Checking linked notes and summaries...</p> : null}
            {archiveModal.usage ? (
              <p className={archiveModal.usage.has_links ? "warning-text" : "muted"}>
                Linked notes: {archiveModal.usage.note_count} | Linked quarterly summaries:{" "}
                {archiveModal.usage.quarterly_summary_count}
              </p>
            ) : null}
            {archiveModal.usage?.has_links ? (
              <p className="warning-text">
                This company has linked records. Historical data will remain intact after archive.
              </p>
            ) : null}
            {archiveModal.error ? <p className="error">{archiveModal.error}</p> : null}

            <div className="actions">
              <button
                type="button"
                className="secondary"
                onClick={closeArchiveModal}
                disabled={archiveModal.submitting}
              >
                Cancel
              </button>
              <button
                type="button"
                className="danger"
                disabled={archiveModal.loadingUsage || archiveModal.submitting}
                onClick={() => void confirmArchive()}
              >
                {archiveModal.submitting
                  ? "Archiving..."
                  : archiveModal.usage?.has_links
                    ? "Confirm Archive"
                    : "Archive"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
