import axios from 'axios';
const baseURL = import.meta.env.VITE_API_BASE_URL?.trim();
const client = axios.create({ baseURL, withCredentials: true, withXSRFToken: true, xsrfCookieName: 'XSRF-TOKEN', xsrfHeaderName: 'X-XSRF-TOKEN', timeout: 15000 });
export class ApiError extends Error {
  constructor(message, status, code) { super(message); this.status = status; this.code = code; }
}
export async function request(method, url, { data, params, signal, responseType, session = true } = {}) {
  if (!baseURL) throw new ApiError('The service is currently unavailable. Try again when the API is configured.', 503, 'unconfigured');
  try { return (await client.request({ method, url, data, params, signal, responseType })).data; }
  catch (error) {
    if (axios.isCancel(error)) throw error;
    const status = error.response?.status;
    if (status === 401 && session) window.dispatchEvent(new Event('ayurgenix:session-expired'));
    const message = status === 403 ? 'You do not have permission to perform this action.' :
      typeof error.response?.data?.message === 'string' ? error.response.data.message :
      status ? 'The service could not complete your request.' : 'Unable to reach the service. Check your connection and retry.';
    throw new ApiError(message, status, error.response?.data?.code);
  }
}
export const id = value => encodeURIComponent(String(value));
export const get = (path, params, signal) => request('get', path, { params, signal });
export const post = (path, data) => request('post', path, { data });
export const patch = (path, data) => request('patch', path, { data });
export function subscribe(path, onUpdate) {
  if (!baseURL || !window.WebSocket) return () => {};
  const url = new URL(baseURL.replace(/\/$/, '') + path, window.location.origin);
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  let socket;
  const start = window.setTimeout(() => {
    socket = new WebSocket(url);
    socket.addEventListener('message', onUpdate);
  }, 0);
  return () => {
    window.clearTimeout(start);
    if (!socket) return;
    socket.removeEventListener('message', onUpdate);
    if (socket.readyState === WebSocket.OPEN) socket.close();
    if (socket.readyState === WebSocket.CONNECTING) socket.addEventListener('open', () => socket.close(), { once: true });
  };
}
export const download = (path, params) => request('get', path, { params, responseType: 'blob' });
export function multipart(values) {
  const data = new FormData();
  for (const [key, value] of Object.entries(values)) {
    if (value instanceof File) data.append(key, value);
    else if (Array.isArray(value) && value.every(item => item instanceof File)) value.forEach(file => data.append(key, file));
    else if (value != null) data.append(key, typeof value === 'object' ? JSON.stringify(value) : String(value));
  }
  return data;
}
export function saveFile(blob, filename) {
  const href = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = href;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}
export function safeExternalUrl(value) {
  try { const url = new URL(value); return ['https:', 'http:'].includes(url.protocol) ? url.href : undefined; }
  catch { return undefined; }
}
export const resource = path => ({
  list: (params, signal) => get(path, params, signal),
  detail: (key, signal) => get(path + '/' + id(key), undefined, signal),
  create: data => post(path, data),
  update: (key, data) => patch(path + '/' + id(key), data),
  action: (key, action, data) => post(path + '/' + id(key) + '/actions/' + id(action), data),
});
