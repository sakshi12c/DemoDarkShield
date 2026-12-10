import axios from "axios";

const BACKEND_URL = (process.env.REACT_APP_BACKEND_URL || "").replace(/\/+$/, "");
export const API = `${BACKEND_URL}/api`;

export const getClientId = () => {
  let id = localStorage.getItem("ds_device_id") || localStorage.getItem("darkshield_client_id");
  if (!id) {
    id = (typeof crypto !== "undefined" && crypto.randomUUID)
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`;
    localStorage.setItem("ds_device_id", id);
  }
  return id;
};
export const getDeviceId = getClientId; // compatibility for existing components

export const apiClient = axios.create();
apiClient.interceptors.request.use((config) => {
  config.headers = config.headers || {};
  config.headers["X-Client-Id"] = getClientId();
  return config;
});

export const scanUrl = (url) => apiClient.post(`${API}/scan/url`, { url }).then((r) => r.data);
export const scanScreenshot = (text, filename) => apiClient.post(`${API}/scan/screenshot`, { text, filename }).then((r) => r.data);
export const getScan = (id) => apiClient.get(`${API}/scans/${id}`).then((r) => r.data);
export const listScans = () => apiClient.get(`${API}/scans`).then((r) => r.data);
export const deleteScan = (id) => apiClient.delete(`${API}/scans/${id}`);
export const clearScans = () => apiClient.delete(`${API}/scans`);
export const downloadPdf = async (id) => {
  const response = await apiClient.get(`${API}/scans/${id}/pdf`, { responseType: "blob" });
  const blobUrl = URL.createObjectURL(response.data);
  const a = document.createElement("a"); a.href = blobUrl; a.download = `DarkShield_${id.slice(0, 8)}.pdf`;
  document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(blobUrl);
};
export const pdfUrl = (id) => `${API}/scans/${id}/pdf`; // kept for compatibility; use downloadPdf for protected PDF
export const errMsg = (e) => {
  const d = e?.response?.data?.detail;
  if (Array.isArray(d)) return d[0]?.msg || "Invalid input.";
  if (d) return d;
  if (!e?.response) return "Can't reach the DarkShield server. If it was asleep, wait 1 minute and try again.";
  return `Server error (${e.response.status}). Please try again.`;
};
