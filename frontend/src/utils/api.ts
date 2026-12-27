import axios from "axios";

const CLIENT_ID_KEY = "termtalk_client_id";

// A random id per browser. The backend only shows each id its own documents.
export const getClientId = (): string | null => {
  if (typeof window === "undefined") return null;
  let id = window.localStorage.getItem(CLIENT_ID_KEY);
  if (!id) {
    id = window.crypto.randomUUID();
    window.localStorage.setItem(CLIENT_ID_KEY, id);
  }
  return id;
};

const api_url = axios.create({
  baseURL: process.env.NEXT_PUBLIC_BACKEND_URL,
  headers: { "Content-Type": "application/json" },
});

api_url.interceptors.request.use((config) => {
  const clientId = getClientId();
  if (clientId) config.headers.set("X-Client-Id", clientId);
  return config;
});

export default api_url;
