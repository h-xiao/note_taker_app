const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

function buildUrl(path, params = {}) {
  const url = new URL(`${API_BASE}${path}`, window.location.origin);
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      url.searchParams.set(key, value);
    }
  });
  return url.toString();
}

async function request(path, options = {}, params = null) {
  const url = params ? buildUrl(path, params) : `${API_BASE}${path}`;
  let response;
  try {
    response = await fetch(url, {
      headers: {
        ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
        ...(options.headers || {})
      },
      ...options
    });
  } catch (networkError) {
    const error = new Error(
      `Cannot reach backend API (${API_BASE}). Start backend on http://localhost:8000 and try again.`
    );
    error.status = 0;
    error.cause = networkError;
    throw error;
  }

  let data = null;
  const text = await response.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!response.ok) {
    const detail = data?.detail;
    const message =
      (typeof detail === "string" ? detail : null) ||
      (detail && typeof detail.message === "string" ? detail.message : null) ||
      (typeof data?.message === "string" ? data.message : null) ||
      `Request failed: ${response.status}`;
    const error = new Error(message);
    error.status = response.status;
    error.data = data;
    error.detail = detail ?? null;
    throw error;
  }

  return data;
}

export function getUsers() {
  return request("/users");
}

export function getCompanies(companyType = "", { includeArchived = false } = {}) {
  const params = {};
  if (companyType) params.company_type = companyType;
  if (includeArchived) params.include_archived = "true";
  return request("/companies", {}, Object.keys(params).length ? params : null);
}

export function getCompanyUsage(companyId) {
  return request(`/companies/${companyId}/usage`);
}

export function archiveCompany(companyId, confirmLinked = false) {
  return request(
    `/companies/${companyId}`,
    { method: "DELETE" },
    { confirm_linked: confirmLinked ? "true" : "false" }
  );
}

export function unarchiveCompany(companyId) {
  return request(`/companies/${companyId}/unarchive`, { method: "POST" });
}

export function getNotes(filters = {}) {
  return request("/notes", {}, filters);
}

export function createNote(payload) {
  return request("/notes", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function updateNote(noteId, payload) {
  return request(`/notes/${noteId}`, {
    method: "PATCH",
    body: JSON.stringify(payload)
  });
}

export function getNoteHistory(noteId) {
  return request(`/notes/${noteId}/history`);
}

export function archiveNote(noteId) {
  return request(`/notes/${noteId}`, { method: "DELETE" });
}

export function unarchiveNote(noteId) {
  return request(`/notes/${noteId}/unarchive`, { method: "POST" });
}

export function deleteNote(noteId) {
  return archiveNote(noteId);
}

export function uploadTextNote(formData) {
  return request("/notes/upload-text", {
    method: "POST",
    body: formData
  });
}

export function getWeeklyAgenda(groupBy) {
  return request("/weekly-agenda", {}, { group_by: groupBy });
}

export function getQuarterlyView(year, quarter, companyId) {
  return request(`/quarterly/${year}/${quarter}/companies/${companyId}`);
}

export function generateQuarterlySummary(year, quarter, companyId) {
  return request(`/quarterly/${year}/${quarter}/companies/${companyId}/generate`, {
    method: "POST"
  });
}
