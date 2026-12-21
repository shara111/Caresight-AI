export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function request(path, options) {
  let response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch {
    throw new ApiError('Cannot reach the CareSight server. Is the backend running?', 0);
  }
  if (response.status === 204) return null;
  const body = await response.json().catch(() => null);
  if (!response.ok || body === null) {
    // The development proxy answers with a non-JSON 5xx when the backend is down.
    const fallback = 'Cannot reach the CareSight server. Is the backend running?';
    throw new ApiError(body?.error || fallback, response.status);
  }
  return body;
}

export const getHealth = () => request('/health');
export const getSamples = () => request('/samples');
export const analyzeSample = (id) => request(`/samples/${id}/analyze`, { method: 'POST' });
export const getIncidents = () => request('/incidents');
export const startSession = () => request('/sessions', { method: 'POST' });
export const endSession = (id) => request(`/sessions/${id}`, { method: 'DELETE', keepalive: true });

export function analyzeVideo(file) {
  const form = new FormData();
  form.append('video', file);
  return request('/analyze/video', { method: 'POST', body: form });
}

export const sendFrame = (id, t, blob) =>
  request(`/sessions/${id}/frames?t=${t.toFixed(3)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'image/jpeg' },
    body: blob,
  });

export const reviewIncident = (id, status) =>
  request(`/incidents/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status }),
  });
