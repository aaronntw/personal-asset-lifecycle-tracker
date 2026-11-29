export async function api(path, method = "GET", body) {
  const response = await fetch("/api" + path, {
    method,
    credentials: "same-origin",
    headers: {
      ...(body instanceof FormData ? {} : {"Content-Type": "application/json"}),
      "X-Requested-With": "AssetTracker",
    },
    body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
  });
  const data = await response
    .json()
    .catch(() => ({ detail: "The server returned an unexpected response" }));
  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((x) => x.msg).join("; ")
      : data.detail;
    const error = new Error(detail || "Request failed");
    error.status = response.status;
    throw error;
  }
  return data;
}
export const number = (value) => Number(value || 0);
export const fmt = (value) =>
  Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 2 });
export function totals(statuses) {
  return {
    overdue: statuses.filter((s) => s.state === "overdue").length,
    soon: statuses.filter((s) => s.state === "due soon").length,
  };
}
