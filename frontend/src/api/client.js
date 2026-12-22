// The one place that talks to the backend. Every error comes back from the API as
// {"error": {"code", "message", "next_step"}}; this turns it into an ApiError.

export class ApiError extends Error {
  constructor(code, message, nextStep, status) {
    super(message);
    this.code = code;
    this.nextStep = nextStep;
    this.status = status;
  }
}

export const NETWORK_ERROR = new ApiError("NETWORK_ERROR", "The server is not responding.", "Check that the backend is running.", 0);

export async function request(path, { method = "GET", body } = {}) {
  let res;
  try {
    res = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw NETWORK_ERROR;
  }
  const data = await res.json().catch(() => null);
  if (res.ok) return data;
  const err = data?.error;
  if (err) throw new ApiError(err.code, err.message, err.next_step, res.status);
  throw NETWORK_ERROR;
}
