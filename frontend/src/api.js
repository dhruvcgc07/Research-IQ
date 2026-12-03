// Local development works without configuration; hosted builds use Vercel's
// public backend URL. The demo code, if enabled, is entered by the visitor.
const apiBase = (import.meta.env.VITE_API_URL || "http://localhost:5000").replace(/\/+$/, "");

export async function apiPost(path, data) {
  let code = sessionStorage.getItem("researchiq_demo_code") || "";
  const send = () => fetch(`${apiBase}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(code ? {"X-ResearchIQ-Demo-Code": code} : {}),
    },
    body: JSON.stringify(data),
  });
  let response = await send();
  let result = await response.json().catch(() => ({}));
  if (response.status === 401 && result.code === "DEMO_CODE_REQUIRED") {
    sessionStorage.removeItem("researchiq_demo_code");
    code = window.prompt("Enter the ResearchIQ demo access code:") || "";
    if (!code) throw new Error("Demo access code required.");
    response = await send();
    result = await response.json().catch(() => ({}));
    if (response.ok) sessionStorage.setItem("researchiq_demo_code", code);
  }
  if (!response.ok) {
    if (response.status === 401) sessionStorage.removeItem("researchiq_demo_code");
    throw new Error(result.reply || result.error || `Server ${response.status}. Please try again later.`);
  }
  if (!Object.keys(result).length) throw new Error("The backend did not return a valid response. Please try again.");
  return result;
}
