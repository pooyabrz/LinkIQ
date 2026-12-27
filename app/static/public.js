const code = location.pathname.split("/").pop(),
  form = document.querySelector("form");
document.querySelector("#report").href = "/#report/" + encodeURIComponent(code);
const result = await fetch(location.pathname, {
  method: "HEAD",
  redirect: "manual",
});
document.querySelector("h1").textContent =
  {
    401: "Password required",
    403: "This link is blocked",
    404: "Link not found",
    410: "This link is no longer active",
    429: "Too many attempts",
    503: "Temporarily unavailable",
  }[result.status] || "Link unavailable";
if (result.status === 401) form.hidden = false;
form.onsubmit = async (e) => {
  e.preventDefault();
  const r = await fetch("/api/v1/u/" + code + "/unlock", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-LinkIQ": "1" },
    body: JSON.stringify({ password: form.querySelector("input").value }),
  });
  if (r.ok) location.reload();
  else
    document.querySelector("[role=alert]").textContent = (
      await r.json()
    ).error.message;
};
