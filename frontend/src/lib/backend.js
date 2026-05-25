const LOCAL_HOSTNAMES = new Set(["localhost", "127.0.0.1", "::1"]);

function isLocalHostname(hostname) {
  return LOCAL_HOSTNAMES.has((hostname || "").toLowerCase());
}

export function getBackendOrigin() {
  const configured = (process.env.REACT_APP_BACKEND_URL || "").trim().replace(/\/+$/, "");

  if (typeof window === "undefined") {
    return configured || "http://localhost:8000";
  }

  const pageUrl = new URL(window.location.href);
  if (!configured) {
    if (isLocalHostname(pageUrl.hostname) && pageUrl.port === "3000") {
      return `${pageUrl.protocol}//${pageUrl.hostname}:8000`;
    }
    return pageUrl.origin;
  }

  try {
    const backendUrl = new URL(configured);
    if (isLocalHostname(pageUrl.hostname) && isLocalHostname(backendUrl.hostname)) {
      backendUrl.hostname = pageUrl.hostname;
    }
    return backendUrl.origin;
  } catch {
    return configured;
  }
}

export function getApiBaseUrl() {
  return `${getBackendOrigin()}/api`;
}

export function buildBackendUrl(path) {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${getBackendOrigin()}${normalizedPath}`;
}
