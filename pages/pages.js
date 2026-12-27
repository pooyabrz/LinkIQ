const $ = (selector) => document.querySelector(selector);
const form = $("form"),
  dialog = $("dialog"),
  list = $("#list");
const base = new URL("./", location.href);
let originals = [],
  links = [],
  editing,
  timer;
const shortURL = (code) => new URL(code + "/", base).href;

function theme(dark) {
  document.documentElement.classList.toggle("dark", dark);
  $("#theme").textContent = dark ? "Light mode" : "Dark mode";
}
theme(localStorage.getItem("linkiq.theme") === "dark");
$("#theme").onclick = () => {
  const dark = !document.documentElement.classList.contains("dark");
  theme(dark);
  localStorage.setItem("linkiq.theme", dark ? "dark" : "light");
};

function notice(text) {
  $("#toast").textContent = text;
  $("#toast").hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => ($("#toast").hidden = true), 3000);
}
function element(tag, text, props = {}) {
  const node = document.createElement(tag);
  node.textContent = text;
  return Object.assign(node, props);
}
function render() {
  list.replaceChildren();
  $("#changes").hidden = JSON.stringify(links) === JSON.stringify(originals);
  const query = $("#search").value.trim().toLowerCase();
  for (const link of links) {
    if (!Object.values(link).join(" ").toLowerCase().includes(query)) continue;
    const item = element("article", "", { className: "item" });
    const info = element("div", "", { className: "grow" });
    const actions = element("div", "", { className: "row" });
    const url = shortURL(link.code);
    const published = originals.includes(link);
    info.append(element("b", link.title));
    if (published) {
      const qr = "./static/qr-" + link.code + ".svg";
      item.append(
        element("img", "", { src: qr, alt: "QR code for " + link.code }),
      );
      info.append(element("a", url, { href: url }));
      actions.append(
        element("button", "Copy link", {
          onclick: async () => {
            try {
              await navigator.clipboard.writeText(url);
              notice("Link copied");
            } catch {
              notice("Select the short URL to copy it manually.");
            }
          },
        }),
        element("a", "Download QR", {
          className: "btn",
          href: qr,
          download: link.code + ".svg",
        }),
      );
    } else info.append(element("p", "Draft · " + url));
    info.append(
      element("small", link.destination_url, {
        className: "truncate",
        title: link.destination_url,
      }),
    );
    actions.append(
      element("button", "Edit", { onclick: () => edit(link) }),
      element("button", "Remove", {
        className: "danger",
        onclick: () => {
          if (confirm("Remove /" + link.code + " from the next deployment?")) {
            links = links.filter((row) => row !== link);
            render();
          }
        },
      }),
    );
    item.append(info, actions);
    list.append(item);
  }
}

function edit(link) {
  editing = link;
  form.reset();
  $("#heading").textContent = link ? "Edit link" : "New link";
  for (const [field, value] of Object.entries(link || {}))
    form.elements.namedItem(field).value = value;
  $("[role=alert]").textContent = "";
  preview();
  dialog.showModal();
}
function preview() {
  const code = form.elements.namedItem("code").value;
  $("#preview").textContent = /^[A-Za-z0-9_-]+$/.test(code)
    ? shortURL(code)
    : "Choose 3–64 letters, numbers, hyphens or underscores.";
}
form.oninput = preview;
form.onsubmit = (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(form));
  const url = new URL(data.destination_url);
  const error = $("[role=alert]");
  if (
    !data.title.trim() ||
    !["https:", "http:"].includes(url.protocol) ||
    url.username ||
    url.password ||
    !url.hostname.includes(".") ||
    url.href.startsWith(base.href)
  ) {
    error.textContent =
      "Enter a title and a public HTTP or HTTPS destination outside this site.";
    return;
  }
  if (
    links.some(
      (row) =>
        row !== editing && row.code.toLowerCase() === data.code.toLowerCase(),
    ) ||
    reserved.includes(data.code.toLowerCase())
  ) {
    error.textContent = "Alias is unavailable.";
    return;
  }
  if (editing) links[links.indexOf(editing)] = data;
  else links.unshift(data);
  $("#search").value = "";
  dialog.close();
  render();
};
$("#close").onclick = () => dialog.close();
$("#add").onclick = () => edit();
$("#search").oninput = render;
$("#reset").onclick = () => {
  if (confirm("Discard your unpublished changes?")) {
    links = [...originals];
    render();
  }
};
$("#download").onclick = () => {
  const href = URL.createObjectURL(
    new Blob([JSON.stringify(links, null, 2) + "\n"], {
      type: "application/json",
    }),
  );
  element("a", "", { href, download: "links.json" }).click();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
};
async function read(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error("Unable to load the link directory.");
  return response.json();
}
let reserved = [];
try {
  [originals, reserved] = await Promise.all([
    read("./links.json"),
    read("./static/reserved.json"),
  ]);
  links = [...originals];
  render();
  $("#add").disabled = false;
} catch {
  list.textContent = "Unable to load the directory. Reload to try again.";
}
