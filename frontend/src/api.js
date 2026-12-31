export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

/** Call the backend. The login cookie is sent by the browser and cannot be read by scripts. */
export async function api(path, { method = "GET", body } = {}) {
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      credentials: "same-origin",
      headers: body && !(body instanceof FormData) ? { "Content-Type": "application/json" } : undefined,
      body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "BillSahi cannot be reached. Check that the app is still running, then try again.");
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && path !== "/auth/login" && path !== "/auth/me") window.dispatchEvent(new Event("logged-out"));
    const detail = typeof data?.detail === "string" ? data.detail : "Something went wrong. Try again.";
    throw new ApiError(response.status, detail);
  }
  return data;
}

export const STATUS = {
  queued: { text: "Waiting", tone: "plain" },
  processing: { text: "Processing", tone: "plain" },
  auto_approved: { text: "Approved automatically", tone: "good" },
  needs_review: { text: "Sent to reviewer", tone: "warn" },
  approved: { text: "Approved", tone: "good" },
  rejected: { text: "Rejected", tone: "warn" },
  failed: { text: "Not processed", tone: "plain" },
};

export const rupees = (text,currency="INR") => (text && typeof currency==="string" && currency!=="INR" ? currency+" "+text : text ? `₹${text.replace(/\.00$/, "")}` : "–");
export const day = (iso) => new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
