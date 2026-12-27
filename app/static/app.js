const $ = (selector) => document.querySelector(selector),
  root = $("#root"),
  modal = $("dialog"),
  base = "/api/v1";
let user,
  draft = "",
  timer,
  rows = [],
  offset = 0,
  filters = {},
  current = "links",
  generation = 0;
const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const icons = {
  link: "M10 13a5 5 0 0 0 7 .5l4-4a5 5 0 0 0-7-7l-2 2 M14 11a5 5 0 0 0-7-.5l-4 4a5 5 0 0 0 7 7l2-2",
  chart: "M4 20V9m7 11V3m7 17v-7",
  arrow: "M3 12h17m-7-7 7 7-7 7",
  plus: "M12 4v16M4 12h16",
  copy: "M9 9h12v12H9zM5 15H3V3h12v2",
  qr: "M3 3h6v6H3zM15 3h6v6h-6zM3 15h6v6H3zM15 15h2v2h-2zM21 15v6h-6",
  edit: "M4 16 17 3l4 4L8 20l-5 1zM14 6l4 4",
  close: "m6 6 12 12M18 6 6 18",
  dark: "M21 13a9 9 0 1 1-10-10 9 9 0 0 0 10 10Z",
  menu: "M3 6h18M3 12h18M3 18h18",
  key: "M14 13a6 6 0 1 0-3-3l-8 8v4h4v-3h3v-2zM17 7h.1",
  logout: "M10 3H3v18h7m-1-9h12m-5-5 5 5-5 5",
  shield: "m12 2 9 4v6q-1 6-9 10-8-4-9-10V6zM8 12l3 3 5-6",
  download: "M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
  more: "M5 12h.1M12 12h.1M19 12h.1",
  route: "M5 21V4l-3 3m3-3 3 3M5 16q0-5 6-5h9l-4-4m4 4-4 4",
  pause: "M8 5v14M16 5v14",
  play: "M6 4v16l14-8z",
};
const icon = (name, cls = "") =>
  `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${name === "more" ? 4 : 2}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[name]}"/></svg>`;
const button = (action, label, symbol = action, cls = "ghost icon") =>
  `<button type="button" class="${cls}" data-action="${action}" title="${label}" aria-label="${label}">${icon(symbol)}</button>`;
const brand = `<a class="brand" href="/"><img src="/static/logo.svg" alt="">LinkIQ</a>`;
const date = (value) => (value ? new Date(value).toLocaleString() : "Never");
const input = (name, label, type = "text", value = "", attrs = "") =>
  `<label>${label}<input name="${name}" type="${type}" value="${esc(value)}" ${attrs}></label>`;
const select = (name, label, items, value) =>
  `<select name="${name}" aria-label="${label}">${items.map(([key, text]) => `<option value="${key}" ${key === value ? "selected" : ""}>${text}</option>`).join("")}</select>`;
document.documentElement.classList.toggle(
  "dark",
  localStorage.theme === "dark",
);
async function api(path, method = "GET", body, headers = {}) {
  const response = await fetch(base + path, {
    method,
    headers: {
      "X-LinkIQ": "1",
      "Content-Type": "application/json",
      ...headers,
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 204) return;
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 401 && user) {
      user = null;
      modal.close();
      landing();
    }
    throw new Error(data.error?.message || "Request failed");
  }
  return data;
}
function notify(message) {
  const box = $("#toast");
  box.textContent = message;
  box.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => (box.hidden = true), 3500);
}
function fail(error) {
  if (modal.open) $("dialog [role=alert]").textContent = error.message;
  else notify(error.message);
}
function show(title, html, submit, action) {
  modal.innerHTML = `<div class="line heading"><h2 id="heading">${title}</h2>${button("close", "Close")}</div><form>${html}<span role="alert"></span>${submit ? `<button class="primary">${submit}</button>` : ""}</form>`;
  modal.setAttribute("aria-labelledby", "heading");
  modal.showModal();
  const form = $("dialog form");
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (!action) return;
    const btn = e.submitter;
    if (btn) btn.disabled = true;
    try {
      await action(Object.fromEntries(new FormData(form)), form);
    } catch (error) {
      fail(error);
    } finally {
      if (btn) btn.disabled = false;
    }
  };
  form.querySelector("input,textarea")?.focus();
}
function landing() {
  root.innerHTML = `<div class="public"><header class="top line">${brand}<div class="row"><a class="extra muted" href="#report">Report a link</a>${button("dark", "Toggle theme")}<button class="ghost" data-action="login">Sign in</button><button class="primary" data-action="register">Get started</button></div></header>
 <main><section class="hero"><div><div class="kicker row">${icon("link")} Smart link management</div><h1>Short links.<br><em>Clear insights.</em></h1>
 <p>Turn long URLs into memorable links, share QR codes, and see what gets clicked.</p>
 <form class="quick">${icon("link")}<input aria-label="Destination URL" type="url" required placeholder="Paste your long URL here" maxlength="4096"><button class="primary">Shorten link ${icon("arrow")}</button></form>
 <small>Sign in to save and manage your links.</small></div>
 <div class="art" aria-label="Illustration of a sample link and its clicks"><div class="orbit"></div>
 <div class="sample"><div class="line">Total clicks <span>Last 7 days</span></div><div class="row"><strong>2,486</strong><span class="pill mint">+24.8%</span></div>
 <svg class="chart" viewBox="0 0 350 132"><defs><linearGradient id="fade" x2="0" y2="1"><stop stop-color="#8158ff" stop-opacity=".36"/><stop offset="1" stop-color="#8158ff" stop-opacity=".02"/></linearGradient></defs>
 <path d="M0 15h350M0 52h350M0 89h350M0 126h350" stroke="var(--border)" stroke-dasharray="4 4"/>
 <path id="curve" d="M2 109C30 105 36 74 61 80S95 108 122 77S156 33 180 48S211 89 244 55S274 18 298 32S326 15 346 9" fill="none" stroke="#7444ff" stroke-width="4" stroke-linecap="round"/>
 <path d="M2 109C30 105 36 74 61 80S95 108 122 77S156 33 180 48S211 89 244 55S274 18 298 32S326 15 346 9V130H2Z" fill="url(#fade)"/><circle cx="344" cy="10" r="5" fill="#7444ff" stroke="white" stroke-width="2"/></svg>
 <div class="line">${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => `<span>${d}</span>`).join("")}</div></div>
 <div class="floating row"><img src="/static/logo.svg" alt=""><b>link.iq/launch</b>${icon("copy")}</div>
 <span class="spark">✦</span><svg class="pointer" viewBox="0 0 80 84"><path d="M7 5 70 39 45 45 65 68 52 78 32 53 19 74Z" fill="#6941f5" stroke="white" stroke-width="5" stroke-linejoin="round"/></svg></div></section>
 <section class="features">${[
   [
     "link",
     "Custom short links",
     "Pick a memorable alias and change the destination anytime.",
   ],
   [
     "chart",
     "Click analytics",
     "Discover trends across devices, browsers, and referring sites.",
   ],
   [
     "qr",
     "Downloadable QR codes",
     "Take a link offline with a crisp, print-ready QR code.",
   ],
 ]
   .map(
     ([i, title, text]) =>
       `<article>${icon(i)}<h3>${title}</h3><p>${text}</p></article>`,
   )
   .join("")}</section></main>
 <footer class="line"><a href="#report">Report a link</a><a href="/api/docs">API documentation</a></footer></div>`;
  $(".quick").onsubmit = (e) => {
    e.preventDefault();
    draft = $(".quick input").value;
    auth("register");
  };
}
function auth(mode, token) {
  const registering = mode === "register",
    forgot = mode === "forgot",
    reset = mode === "reset";
  const title = {
    register: "Create account",
    login: "Sign in",
    forgot: "Send reset link",
    reset: "Reset password",
  }[mode];
  show(
    title,
    `${draft ? "<p>Your destination will be ready after sign-in.</p>" : ""}
 ${reset ? "" : input("email", "Email address", "email", "", 'required autocomplete="email"')}
 ${forgot ? "" : input("password", reset ? "New password" : "Password", "password", "", `required autocomplete="${registering || reset ? "new" : "current"}-password"`)}
 ${registering || reset ? "<small>Use at least 12 characters. Avoid common passwords.</small>" : ""}
 <div class="line wrap"><button type="button" class="ghost" data-action="${registering || forgot ? "login" : "register"}">${registering || forgot ? "Sign in instead" : "Create account"}</button>${mode === "login" ? '<button type="button" class="ghost" data-action="forgot">Forgot password?</button>' : ""}</div>`,
    title,
    async (data) => {
      if (token) data.token = token;
      const result = await api(
        "/auth/" +
          (forgot
            ? "password-reset/request"
            : reset
              ? "password-reset/confirm"
              : mode),
        "POST",
        data,
      );
      modal.close();
      if (result.message) {
        notify(result.message);
        return;
      }
      user = result;
      await render("links");
      if (draft) editor();
    },
  );
}
function report(code = "") {
  show(
    "Report a link",
    input(
      "code",
      "Short code",
      "text",
      code,
      'required pattern="[A-Za-z0-9_\\-]{3,64}"',
    ) +
      '<label>What happened?<textarea name="reason" minlength="4" maxlength="1000" required></textarea></label>',
    "Send report",
    async (data) => {
      const result = await api("/reports", "POST", data);
      modal.close();
      notify(result.message);
    },
  );
}

const pages = {
  links: ["My links", "Manage your short links and QR codes.", "link"],
  analytics: ["Analytics", "Explore your click activity in UTC.", "chart"],
  keys: ["API keys", "Manage access for your integrations.", "key"],
  reports: ["Moderation", "Review reported links.", "shield"],
};
async function render(page = "links", link) {
  current = page;
  const [title, subtitle] = pages[page];
  root.innerHTML = `<div class="mobile line">${brand}${button("menu", "Toggle menu")}</div><aside>${brand}<button class="primary" data-action="create">${icon("plus")} Create link</button>
 <nav>${Object.entries(pages)
   .filter(([k]) => k !== "reports" || user.moderator)
   .map(
     ([k, [label, , symbol]]) =>
       `<a href="#${k}" class="${page === k ? "active" : ""}">${icon(symbol)}${label}</a>`,
   )
   .join("")}</nav>
 <nav class="bottom"><a href="/api/docs" target="_blank">${icon("route")}API docs</a><a href="#report">${icon("shield")}Report a link</a><button class="ghost" data-action="dark">${icon("dark")} Toggle theme</button>
 <div class="row"><span class="avatar">${esc(user.email[0].toUpperCase())}</span><small class="truncate" title="${esc(user.email)}">${esc(user.email)}</small>${button("logout", "Sign out")}</div></nav></aside>
 <main class="workspace"><header class="line wrap"><div><h1>${title}</h1><p>${subtitle}</p></div>${page === "links" ? `<button class="primary" data-action="create">${icon("plus")} Create link</button>` : page === "keys" ? '<button class="primary" data-action="newkey">Create key</button>' : ""}</header><div id="controls"></div><section id="content" class="stack" aria-live="polite">Loading…</section></main>`;
  const gen = ++generation;
  try {
    if (page === "links") {
      $("#controls").innerHTML =
        `<form class="row wrap toolbar"><input type="search" name="q" aria-label="Search links" placeholder="Search links or tags…" value="${esc(filters.q)}">
 ${select("status", "Status", [["", "All statuses"], ...["Active", "Paused", "Expired", "Blocked"].map((x) => [x.toLowerCase(), x])], filters.status)}
 ${select(
   "sort",
   "Sort",
   [
     ["newest", "Newest first"],
     ["oldest", "Oldest first"],
     ["clicks", "Most clicks"],
   ],
   filters.sort,
 )}
 <a class="btn" href="${base}/exports/links">${icon("download")} CSV</a><button type="button" data-action="bulk">Bulk add</button></form>`;
      const form = $(".toolbar");
      let wait;
      form.oninput = () => {
        clearTimeout(wait);
        wait = setTimeout(() => {
          if (form.isConnected) {
            filters = Object.fromEntries(new FormData(form));
            offset = 0;
            list().catch(fail);
          }
        }, 250);
      };
      form.onsubmit = (e) => {
        e.preventDefault();
        form.oninput();
      };
      await list();
    } else if (page === "analytics") await analytics(link);
    else if (page === "keys") {
      const keys = await api("/api-keys");
      if (gen !== generation) return;
      $("#content").innerHTML = keys.length
        ? keys
            .map(
              (k) =>
                `<article class="card line wrap"><div><h3>${esc(k.name)}</h3><p>${k.scopes.join(" + ")} · Expires ${date(k.expires_at)}</p><small>Last used · ${date(k.last_used)}</small></div><button class="danger" data-action="revoke" data-id="${k.id}">Revoke</button></article>`,
            )
            .join("")
        : empty(
            "key",
            "No API keys",
            "Create a scoped key to use the REST API.",
          );
    } else {
      const reports = await api("/moderation/reports");
      if (gen !== generation) return;
      $("#content").innerHTML =
        reports
          .map(
            (r) =>
              `<article class="card stack"><h3>${esc(r.code)} · ${r.status}</h3><p class="truncate">${esc(r.url)}</p><p>${esc(r.reason)}</p>${r.resolution ? esc(r.resolution) : `<button data-action="review" data-id="${r.id}">Review</button>`}</article>`,
          )
          .join("") ||
        empty("shield", "No reports", "Reports will appear here.");
    }
  } catch (error) {
    if ($("#content") && generation === gen)
      $("#content").textContent = error.message;
    else fail(error);
  }
}
const empty = (symbol, title, text, extra = "") =>
  `<div class="card empty">${icon(symbol, "tile")}<h2>${title}</h2><p>${text}</p>${extra}</div>`;
const badge = (l) =>
  `<span class="pill ${l.status === "active" ? "mint" : "neutral"}">${l.status}</span>`;
async function list() {
  const gen = ++generation;
  const result = await api(
    "/urls?" + new URLSearchParams({ ...filters, cursor: offset, limit: 10 }),
  );
  if (gen !== generation) return;
  rows = result.data;
  if (!rows.length && offset) {
    offset = Math.max(0, offset - 10);
    return list();
  }
  $("#content").innerHTML = rows.length
    ? `<div class="list">${rows
        .map(
          (l, i) => `<article class="item" data-index="${i}">
 ${icon(l.protected ? "shield" : "link", "tile")}<div class="grow"><h3 class="truncate">${esc(l.title || new URL(l.destination_url).hostname)}</h3>
 <a class="truncate" href="${esc(l.short_url)}" target="_blank">${esc(l.short_url.replace(/^https?:\/\//, ""))}</a><small class="truncate">${esc(l.destination_url)}</small></div>
 ${badge(l)}<button class="ghost" data-action="stats">${icon("chart")} ${l.clicks} clicks</button>
 <div class="row">${button("copy", "Copy link", "copy", "icon")}${button("qr", "Show QR code", "qr", "icon")}${button("edit", "Edit link")}${button("more", "Link details")}</div></article>`,
        )
        .join("")}</div>
 <div class="line"><small>${offset + 1}–${offset + rows.length} of ${result.total} links</small><div class="row"><button data-action="prev" ${offset ? "" : "disabled"}>Previous</button><button data-action="next" ${result.next_cursor ? "" : "disabled"}>Next</button></div></div>`
    : filters.q || filters.status
      ? empty("link", "No matches", "Try a different search or status.")
      : empty(
          "link",
          "Create your first link",
          "Your short links, QR codes, and click counts will live here.",
          '<button class="primary" data-action="create">Create link</button>',
        );
}
function editor(l) {
  const d = l?.expires_at ? new Date(l.expires_at) : null;
  const local = d
    ? new Date(d.getTime() - d.getTimezoneOffset() * 60000)
        .toISOString()
        .slice(0, 16)
    : "";
  show(
    l ? "Edit link" : "Create link",
    `${input("destination_url", "Destination URL", "url", l?.destination_url || draft, 'required placeholder="https://example.com" maxlength="4096"')}
 ${l ? `<p>${esc(l.short_url)}</p>` : input("custom_alias", "Custom alias", "text", "", 'placeholder="Random if empty" pattern="[a-zA-Z0-9_\\-]{3,64}"')}
 ${input("title", "Title", "text", l?.title, 'maxlength="160" placeholder="Optional"')}
 <div class="cols"><label>Expiration${select("expiry", "Expiration", [
   [l ? "keep" : "default", l ? "Keep current" : `Default · ${user.ttl} min`],
   ["never", "Never"],
   ["date", "Set date"],
 ])}</label>
 ${input("tags", "Tags", "text", l?.tags.join(", "), 'placeholder="launch, news"')}</div>
 <div id="expiry" hidden>${input("expires", "Expires at (local time)", "datetime-local", local)}</div>
 <details><summary>Protection & description</summary><div class="stack">
 ${input("password", "Link password", "password", "", 'autocomplete="new-password" minlength="8" placeholder="8 or more characters"')}
 ${l?.protected ? '<label class="row"><input type="checkbox" name="clear"> Remove existing password</label>' : ""}
 <label>Description<textarea name="description" maxlength="1000">${esc(l?.description)}</textarea></label></div></details>`,
    l ? "Save changes" : "Create link",
    async (data) => {
      const { expires, expiry, clear, ...payload } = data;
      if (!payload.custom_alias) delete payload.custom_alias;
      if (!payload.password) delete payload.password;
      if (clear) payload.password = null;
      payload.tags = payload.tags
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean);
      if (expiry === "never") payload.expires_at = null;
      if (expiry === "date")
        payload.expires_at = new Date(expires).toISOString();
      const result = await api(
        "/urls" + (l ? "/" + l.code : ""),
        l ? "PATCH" : "POST",
        payload,
      );
      draft = "";
      modal.close();
      offset = 0;
      filters = {};
      await render("links");
      if (!l) qr(result.data, "Link created");
      else notify("Changes saved");
    },
  );
  $("[name=expiry]").onchange = (e) => {
    const active = e.target.value === "date";
    $("#expiry").hidden = !active;
    $("[name=expires]").required = active;
  };
}
function qr(l, title = "QR code") {
  show(
    title,
    `<img class="qr" src="${base}/links/${l.id}/qr?download=false" alt="QR code for your short link"><p>${esc(l.short_url)}</p><div class="line wrap"><a class="btn" href="${base}/links/${l.id}/qr">Download SVG</a><button class="primary" type="button" data-action="copy" data-value="${esc(l.short_url)}">Copy link</button></div>`,
  );
}
function details(l) {
  show(
    "Link details",
    `<div class="line">${badge(l)}<b>/${esc(l.code)}</b></div><p>${esc(l.destination_url)}</p>
 <small>Created · ${date(l.created_at)}<br>Expires · ${date(l.expires_at)}<br>Tags · ${esc(l.tags.join(", ") || "None")}<br>Protection · ${l.protected ? "Password" : "None"}</small>
 <p>URL checks · ${esc(l.security.status || "Unavailable")}<br><small>${esc((l.security.reasons || []).join(", "))} Checked ${l.security.evaluated_at ? date(l.security.evaluated_at) : "—"}. These checks cannot guarantee safety.</small></p>
 <div class="cols" data-index="${rows.indexOf(l)}"><button type="button" data-action="route">Routing & A/B</button><button type="button" data-action="stats">Analytics</button>
 <button type="button" data-action="toggle" ${["blocked", "expired"].includes(l.status) ? "disabled" : ""}>${l.status === "paused" ? "Resume" : "Pause"}</button><button type="button" class="danger" data-action="delete">Delete</button></div>`,
  );
}
function routing(l) {
  show(
    "Routing & A/B",
    `<p>Enabled rules run in order. The first match wins. Unmatched clicks go to weighted variants or your main destination.</p>
 <div id="rules" class="stack"></div><button type="button" id="rule">+ Add rule</button>
 <div id="variants" class="stack"></div><button type="button" id="variant">+ Add variant</button>
 <small>Use distinct names and weights totaling 100%. Remove all variants to stop. Edits start a new revision.</small>`,
    "Save routing",
    async (_, form) => {
      const group = (name) =>
        Array.from(form.querySelectorAll("#" + name + " fieldset"), (field) =>
          Object.fromEntries(
            Array.from(field.querySelectorAll("input,select"), (el) => [
              el.name,
              el.type === "number"
                ? Number(el.value)
                : el.type === "checkbox"
                  ? el.checked
                  : el.type === "datetime-local" && el.value
                    ? new Date(el.value).toISOString()
                    : el.value || null,
            ]),
          ),
        );
      await api("/urls/" + l.code, "PATCH", {
        rules: group("rules"),
        variants: group("variants"),
      });
      modal.close();
      await list();
      notify("Routing saved");
    },
  );
  function add(type, data = {}) {
    const part = document.createElement("fieldset");
    part.className = "stack card";
    const options = (key, values) =>
      select(
        key,
        key,
        [["", "Any " + key], ...values.map((v) => [v, v])],
        data[key],
      );
    const local = (value) =>
      value
        ? new Date(
            Date.parse(value) - new Date(value).getTimezoneOffset() * 60000,
          )
            .toISOString()
            .slice(0, 16)
        : "";
    part.innerHTML = `<div class="line"><b>${type === "rules" ? "Rule" : "Variant"}</b>${button("remove", "Remove", "close")}</div>${input("destination_url", "Destination", "url", data.destination_url, "required")}
 ${
   type === "rules"
     ? `<div class="cols">${options("device", ["Mobile", "Tablet", "Desktop"])}${options("browser", ["Firefox", "Chrome", "Edge", "Safari"])}</div>
 ${input("start", "Start", "datetime-local", local(data.start))}${input("end", "End", "datetime-local", local(data.end))}
 <label class="row"><input type="checkbox" name="enabled" ${data.enabled === false ? "" : "checked"}>Enabled</label>`
     : `<div class="cols">${input("name", "Name", "text", data.name, "required")}${input("weight", "Weight %", "number", data.weight ?? 50, 'required min="1" max="99"')}</div><label class="row"><input type="checkbox" name="track_conversions" ${data.track_conversions ? "checked" : ""}> Pass liq_event to my destination for conversion tracking</label>`
 }`;
    if (type === "rules")
      part.insertAdjacentHTML(
        "beforeend",
        input(
          "country",
          "Country code (requires configured proxy)",
          "text",
          data.country,
          'pattern="[A-Z]{2}" placeholder="Any country"',
        ),
      );
    part.querySelector("button").onclick = () => part.remove();
    $("#" + type).append(part);
  }
  for (const type of ["rules", "variants"]) {
    l[type].forEach((data) => add(type, data));
    $("#" + type.slice(0, -1)).onclick = () => add(type);
  }
}

async function analytics(link) {
  const day = (n) =>
    new Date(Date.now() + n * 86400000).toISOString().slice(0, 10);
  $("#controls").innerHTML =
    `<form class="row wrap toolbar">${link ? `<b>/${esc(link.code)}</b><button type="button" data-action="all">All links</button>` : ""}
 <label>From<input name="start" type="date" value="${day(-29)}" required></label><label>Through<input name="end" type="date" value="${day(0)}" required></label><button>Apply</button><a id="csv" class="btn">Export CSV</a></form>`;
  const form = $(".toolbar");
  async function load() {
    const gen = ++generation;
    const { start, end } = Object.fromEntries(new FormData(form));
    const path =
      (link ? "/links/" + link.id : "") +
      "/analytics?start=" +
      start +
      "&end=" +
      new Date(Date.parse(end) + 86400000).toISOString().slice(0, 10);
    const data = await api(path);
    if (generation !== gen) return;
    $("#csv").href = base + path + "&export=true";
    const max = Math.max(1, ...Object.values(data.timeline));
    $("#content").innerHTML =
      `${!data.enabled || data.dropped || data.queue.dead || data.queue.lag > 60 ? '<p role="alert">Tracking disabled, delayed or interrupted. Counts may be incomplete.</p>' : ""}
 <div class="cards">${[
   ["Eligible clicks", data.total],
   ["Active links in account", data.active],
   ["Bots excluded", data.bots],
 ]
   .map(
     ([label, n]) =>
       `<div class="card"><p>${label}</p><strong>${n}</strong></div>`,
   )
   .join("")}</div>
 <div class="card"><div class="line wrap"><h3>Click trends</h3><small>Updated ${date(data.updated)}</small></div>
 ${
   data.total
     ? `<div class="bars">${Object.entries(data.timeline)
         .map(
           ([key, n]) =>
             `<div tabindex="0" aria-label="${key} · ${n}" style="height:${Math.max(1, (100 * n) / max)}%"></div>`,
         )
         .join(
           "",
         )}</div><div class="line"><small>${start}</small><small>${end}</small></div>`
     : '<p class="empty">No eligible clicks in this period.</p>'
 }</div>
 ${data.experiments.length ? `<section class="card stack"><h3>Variant results</h3>${data.experiments.map((x) => `<p><b>${esc(x.route)}</b> · ${x.conversions} conversions / ${x.exposures} clicks · ${(100 * x.rate).toFixed(1)}%</p>`).join("")}<small>Rates can fluctuate with small samples. Conversions require a server integration.</small></section>` : ""}
 <div class="cols">${Object.entries(data.breakdown)
   .map(
     ([key, counts]) =>
       `<section class="card"><h3>${key}</h3>${
         Object.entries(counts)
           .map(
             ([label, n]) =>
               `<div class="line"><span>${esc(label)}</span><b>${n}</b></div>`,
           )
           .join("") || "<small>No data</small>"
       }</section>`,
   )
   .join("")}</div>
 <small>Counts include successful GET redirects. Suspected bots and HEAD requests are excluded. Device and browser detection are approximate.</small>`;
  }
  form.onsubmit = (e) => {
    e.preventDefault();
    load().catch(fail);
  };
  await load();
}
function newKey() {
  show(
    "Create API key",
    input("name", "Key name", "text", "", "required") +
      input(
        "days",
        "Valid for (days)",
        "number",
        90,
        'min="1" max="365" required',
      ) +
      '<label class="row"><input name="read" type="checkbox" checked> Read links and analytics</label><label class="row"><input name="write" type="checkbox"> Create, edit and delete links</label>',
    "Create key",
    async (data) => {
      const { key } = await api("/api-keys", "POST", {
        name: data.name,
        days: Number(data.days),
        scopes: ["read", "write"].filter((k) => data[k]),
      });
      show(
        "Save your key",
        `<p>This key is shown only once.</p><input readonly aria-label="API key" value="${key}"><button type="button" data-action="copy" data-value="${key}">Copy key</button>`,
      );
      await render("keys");
    },
  );
}
function bulk() {
  const id = crypto.randomUUID();
  show(
    "Bulk add links",
    '<label>One destination per line, up to 100<textarea name="urls" rows="7" required></textarea></label><small>Links use your default expiration.</small>',
    "Create links",
    async (data) => {
      const result = await api(
        "/links/bulk",
        "POST",
        data.urls
          .split(/\r?\n/)
          .filter(Boolean)
          .map((url) => ({ destination_url: url.trim() })),
        { "Idempotency-Key": id },
      );
      show(
        "Import results",
        result.data
          .map((r, i) => `<p>${i + 1} · ${esc(r.code || r.error)}</p>`)
          .join(""),
      );
      offset = 0;
      filters = {};
      await render("links");
    },
  );
}
document.addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-action]");
  if (!btn) return;
  const { action, id, value } = btn.dataset,
    l = rows[btn.closest("[data-index]")?.dataset.index];
  try {
    switch (action) {
      case "menu":
        $("aside").classList.toggle("open");
        break;
      case "dark":
        localStorage.theme = document.documentElement.classList.toggle("dark")
          ? "dark"
          : "light";
        break;
      case "close":
        modal.close();
        break;
      case "login":
      case "register":
      case "forgot":
        auth(action);
        break;
      case "logout":
        await api("/auth/logout", "POST", {});
        location.replace("/");
        location.reload();
        break;
      case "create":
        editor();
        break;
      case "bulk":
        bulk();
        break;
      case "copy":
        await navigator.clipboard.writeText(value || l.short_url);
        if (modal.open) btn.textContent = "Copied";
        else notify("Link copied");
        break;
      case "qr":
        qr(l);
        break;
      case "edit":
        editor(l);
        break;
      case "more":
        details(l);
        break;
      case "route":
        routing(l);
        break;
      case "toggle":
        await api("/urls/" + l.code, "PATCH", {
          status: l.status === "paused" ? "active" : "paused",
        });
        modal.close();
        await list();
        break;
      case "delete":
        show(
          "Delete link?",
          `<p>/${esc(l.code)} will stop working and its code will remain reserved.</p>`,
          "Delete permanently",
          async () => {
            await api("/urls/" + l.code, "DELETE");
            modal.close();
            await list();
          },
        );
        break;
      case "next":
      case "prev":
        offset += action === "next" ? 10 : -10;
        await list();
        break;
      case "stats":
        modal.close();
        history.pushState(null, "", "#analytics");
        await render("analytics", l);
        break;
      case "all":
        await render("analytics");
        break;
      case "newkey":
        newKey();
        break;
      case "revoke":
        show(
          "Revoke key?",
          "<p>Access using this key will stop immediately.</p>",
          "Revoke",
          async () => {
            await api("/api-keys/" + id, "DELETE");
            modal.close();
            await render("keys");
          },
        );
        break;
      case "review":
        show(
          "Review report",
          select("action", "Action", [
            ["dismiss", "Dismiss"],
            ["block", "Block link"],
            ["allow", "Unblock link"],
          ]) + input("reason", "Reason", "text", "", 'required minlength="4"'),
          "Record decision",
          async (data) => {
            await api("/moderation/reports/" + id, "PATCH", data);
            modal.close();
            await render("reports");
          },
        );
        break;
    }
  } catch (error) {
    fail(error);
  }
});
async function navigate() {
  const [page, token] = location.hash.slice(1).split("/");
  if (page === "report" || page === "verify" || page === "reset")
    history.replaceState(null, "", user ? "#" + current : "/");
  if (page === "verify") user = await api("/auth/verify", "POST", { token });
  if (user) await render(Object.hasOwn(pages, page) ? page : current);
  else landing();
  if (page === "report") report(token);
  if (page === "reset") auth("reset", token);
}
window.onhashchange = () => navigate().catch(fail);
try {
  user = await api("/me");
} catch {
  user = null;
}
navigate().catch((error) => {
  landing();
  fail(error);
});
