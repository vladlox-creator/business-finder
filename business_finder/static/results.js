"use strict";
const $ = id => document.getElementById(id);
const places = JSON.parse($("data").textContent); // app.py has sorted them, the most useful first
const PAGE = 50;
let limit = PAGE, found = [];

// Text from the map is only ever added as text, never as HTML
function add(parent, tag, text, className) {
  const element = parent.appendChild(document.createElement(tag));
  if (text) element.textContent = text;
  if (className) element.className = className;
  return element;
}
const page = place => encodeURI(`${document.body.dataset.root}/business/${place.id}`);
const number = value => value.toLocaleString("en-US");

function addIcon(parent, name) {
  const svg = parent.appendChild(document.createElementNS("http://www.w3.org/2000/svg", "svg"));
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  svg.appendChild(document.createElementNS("http://www.w3.org/2000/svg", "use"))
    .setAttribute("href", `${document.body.dataset.root}/static/icons.svg#${name}`);
}

const group = () => document.querySelector("[name=group]:checked").value;
const inGroup = place => !group() || place.group === group();

// cafe finds Café too
const simplify = text => text.toLowerCase().normalize("NFKD").replace(/\p{M}/gu, "").replaceAll("ß", "ss");

function matches(place) {
  const words = simplify($("words").value).split(/\s+/).filter(Boolean);
  const text = simplify(`${place.name} ${place.address} ${place.nearest_address} ${place.postcode}`);
  return inGroup(place) && words.every(word => text.includes(word))
    && (!$("reason").value || place.website_check === $("reason").value)
    && (!$("built").value || place.built === $("built").value)
    && !($("new").checked && place.status)
    && (!$("contact").value || $("contact").value.split(" ").some(detail => place[detail]));
}

// Only the reasons that this tab has
function fillReasons() {
  const counts = new Map();
  for (const place of places.filter(inGroup)) counts.set(place.website_check, (counts.get(place.website_check) || 0) + 1);
  const chosen = $("reason").value;
  $("reason").replaceChildren(new Option("Any reason", ""));
  for (const [check, count] of counts) {
    const text = check === "gone" ? "website gone" : check;
    $("reason").add(new Option(`${text[0].toUpperCase()}${text.slice(1)} (${number(count)})`, check));
  }
  $("reason").value = counts.has(chosen) ? chosen : "";
}

// What the websites of this tab are built with, the most common first
function fillBuilt() {
  const counts = new Map();
  for (const place of places.filter(inGroup)) if (place.built) counts.set(place.built, (counts.get(place.built) || 0) + 1);
  const chosen = $("built").value;
  $("built").replaceChildren(new Option("Built with anything", ""));
  for (const [name, count] of [...counts].sort((a, b) => b[1] - a[1])) $("built").add(new Option(`${name} (${number(count)})`, name));
  $("built").value = counts.has(chosen) ? chosen : "";
  $("built").hidden = !counts.size;
}

// Without a grade, a business comes after the others
const score = place => place.grade ? place.grade[1] : undefined;
const ORDERS = {
  worst: (a, b) => (score(a) ?? 101) - (score(b) ?? 101),
  best: (a, b) => (score(b) ?? -1) - (score(a) ?? -1),
  name: (a, b) => a.name.localeCompare(b.name),
};

function addContact(cell, icon, text, short, link) {
  if (!text) return;
  if (!link) return add(cell, "span", text);
  const button = add(cell, "a");
  button.href = link;
  addIcon(button, icon);
  add(button, "span", text, "wide");
  add(button, "span", short, "short");
}

function addPlace(place) {
  const row = add($("places").tBodies[0], "tr");
  row.dataset.id = place.id;
  const who = add(row, "td", undefined, "who");
  add(who, "a", place.name, "name").href = page(place);
  add(who, "span", [place.address || (place.nearest_address && `near ${place.nearest_address}`), place.postcode]
    .filter(Boolean).join(", "), "muted");
  if (!$("show-map").hidden && place.latitude) {
    const pin = add(who, "button", undefined, "pin");
    Object.assign(pin, { type: "button", title: "Show on the map" });
    pin.setAttribute("aria-label", `Show ${place.name} on the map`);
    addIcon(pin, "pin");
    pin.addEventListener("click", () => locate(place));
  }
  const [sure, proof] = place.open;
  if (sure && group() === "not sure") add(who, "span", proof, "muted");
  else if (sure) add(who, "span", sure, sure === "confirmed open" ? "open" : "muted").title = proof;
  const mark = add(row, "td", undefined, "mark");
  if (place.grade) {
    const [letter, score] = place.grade;
    add(mark, "b", letter, letter).setAttribute("aria-label", `Grade ${letter}`);
    add(mark, "span", String(score), "muted");
  } else add(mark, "span", "–", "muted").title = "No website that can be graded";
  const why = add(row, "td", undefined, `why ${place.tone}`);
  add(why, "b", place.reason);
  add(why, "span", place.detail, "muted");
  for (const [text, address] of place.links) {
    why.append(" ");
    Object.assign(add(why, "a", text), { href: address, target: "_blank", rel: "noopener noreferrer" })
      .setAttribute("aria-label", `${text}: ${place.name}`);
  }
  const contact = add(row, "td", undefined, "contact");
  if (place.status !== "do not contact") {
    addContact(contact, "phone", place.phone, "Call", place.call);
    addContact(contact, "mail", place.email, "Write", place.write);
    addContact(contact, "open", place.form && "Contact form", "Form", place.form);
  }
  const status = $("status").content.firstElementChild.cloneNode(true);
  Object.assign(status.dataset, { place: place.id, name: place.name, saved: place.status });
  status.setAttribute("aria-label", `Status of ${place.name}`);
  status.value = place.status;
  add(row, "td", undefined, "state").append(status);
}

function showRows() {
  $("places").tBodies[0].replaceChildren();
  $("places").hidden = !found.length;
  found.slice(0, limit).forEach(addPlace);
  $("more").hidden = found.length <= limit;
}

// What the reasons are, in the order of the list
const REASONS = {
  broken: "broken", "no real website": "with only a placeholder", "needs work": "with a problem", gone: "gone",
  "only on another platform": "only on another platform", "no website known": "without a website on the map",
};

function countReasons() {
  return Object.entries(REASONS).map(([check, text]) => [found.filter(place => place.website_check === check).length, text])
    .filter(([count]) => count).map(([count, text]) => `${number(count)} ${text}`).join(", ");
}

function show() {
  limit = PAGE;
  found = places.filter(matches);
  if ($("sort").value) found.sort(ORDERS[$("sort").value]);
  const reasons = group() === "ready" || group() === "no contact" || group() === "not sure" ? countReasons() : "";
  $("found").textContent = !found.length ? "No business matches. Try fewer filters"
    : reasons || `${number(found.length)} business${found.length > 1 ? "es" : ""}`;
  showRows();
  if ($("export")) {
    $("ids").value = found.map(place => place.id).join(" ");
    $("export").lastElementChild.textContent = `Export ${number(found.length)} row${found.length === 1 ? "" : "s"}`;
    $("export").disabled = !found.length;
  }
  remember();
  if (map) drawMap();
}

// The filters are in the address, so they are still there when you come back
function remember() {
  const filters = new URLSearchParams({ tab: group() || "all" });
  for (const id of ["words", "reason", "contact", "built", "sort"]) if ($(id).value) filters.set(id, $(id).value);
  if ($("new").checked) filters.set("new", "1");
  history.replaceState(null, "", `?${filters}`);
}

function recall() {
  const filters = new URLSearchParams(location.search);
  const tab = [...document.getElementsByName("group")].find(one => (one.value || "all") === filters.get("tab"));
  if (tab) tab.checked = true;
  fillReasons();
  fillBuilt();
  for (const id of ["words", "reason", "contact", "built", "sort"]) $(id).value = filters.get(id) || "";
  for (const id of ["reason", "contact", "built", "sort"]) if (!$(id).value) $(id).value = "";  // an unknown choice in the address
  $("new").checked = filters.has("new");
}
addEventListener("pageshow", event => { if (event.persisted) location.reload(); });

// The map loads from another website, so it waits for a click
const COLORS = { bad: "#a5280f", warn: "#b06f00" };
let map, points, circles = new Map();

// What you see after a click on a point
function popupOf(place) {
  const popup = document.createElement("div");
  add(popup, "a", place.name, "name").href = page(place);
  if (place.grade) {
    const mark = add(popup, "span", undefined, "mark");
    add(mark, "b", place.grade[0], place.grade[0]);
  }
  add(popup, "p", place.reason);
  if (place.address) add(popup, "p", place.address, "muted");
  if (place.phone && place.status !== "do not contact") {
    // The address starts with tel: here, so it can never be a script
    if (place.call) add(popup, "a", place.phone).href = `tel:${place.call.replace(/[^+\d]/g, "")}`;
    else add(popup, "span", place.phone);
  }
  return popup;
}

// From a row to its point on the map
function locate(place) {
  openMap(true);
  const circle = circles.get(place.id);
  map.setView(circle.getLatLng(), Math.max(map.getZoom(), 16), { animate: false });
  circle.openPopup();
  mark(place);
  if (!$("both").classList.contains("split")) $("map").scrollIntoView({ block: "start" });
}

function mark(place) {
  const index = found.indexOf(place);
  if (index >= limit) { limit = index + 1; showRows(); }
  document.querySelector(".marked")?.classList.remove("marked");
  const row = $("places").tBodies[0].rows[index];
  row.classList.add("marked");
  row.scrollIntoView({ block: "nearest" });
}

function drawMap() {
  points.clearLayers();
  circles.clear();
  for (const place of found) {
    const circle = L.circleMarker([place.latitude, place.longitude], {
      radius: 7, color: "#fff", weight: 1.5, fillOpacity: 0.95, fillColor: COLORS[place.tone] || "#55625f",
    }).bindPopup(() => popupOf(place)).on("click", () => mark(place)).addTo(points);
    circles.set(place.id, circle);
  }
  if (found.length) map.fitBounds(points.getBounds(), { padding: [24, 24], maxZoom: 16, animate: false });
}

// On a wide screen, the map is next to the list and stays there
const wide = matchMedia("(min-width: 1440px)");
function splitScreen() {
  const split = wide.matches && !$("map").hidden;
  $("both").classList.toggle("split", split);
  document.querySelector("main").classList.toggle("full", split);
  map?.invalidateSize();
}
wide.addEventListener("change", splitScreen);

function openMap(open) {
  if (open !== $("map").hidden) return;
  $("map").hidden = !open;
  splitScreen();
  $("show-map").setAttribute("aria-expanded", open);
  if (map || !open) return map?.invalidateSize();
  map = L.map("map", { preferCanvas: true }).setView([0, 0], 1);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  points = L.featureGroup().addTo(map);
  drawMap();
}
$("show-map").addEventListener("click", () => openMap($("map").hidden));

$("more-filters").addEventListener("click", () => {
  const open = $("other-filters").classList.toggle("open");
  $("more-filters").setAttribute("aria-expanded", open);
});
$("filters").addEventListener("input", event => { if (event.target.name === "group") { fillReasons(); fillBuilt(); } show(); });
$("filters").addEventListener("submit", event => event.preventDefault());
$("more").addEventListener("click", () => { limit += PAGE; showRows(); });
document.addEventListener("saved", event => {
  places.find(place => place.id === event.target.dataset.place).status = event.target.value;
});
// The export of a big list takes many seconds, so the button says that it is working
$("export")?.form.addEventListener("submit", async event => {
  event.preventDefault();
  const text = $("export").lastElementChild, before = text.textContent;
  text.textContent = "Saving...";
  $("export").disabled = true;
  try {
    const answer = await fetch(event.target.action, { method: "POST", body: new URLSearchParams(new FormData(event.target)) });
    if (!answer.ok) throw new Error();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(await answer.blob());
    const header = answer.headers.get("Content-Disposition"), any = header.match(/filename\*=UTF-8''([^;]+)/i);
    link.download = any ? decodeURIComponent(any[1]) : header.match(/filename="?([^";]+)/)[1]; // * is for all letters
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    text.textContent = before;
  } catch {
    text.textContent = "Not saved. Try again";
  }
  $("export").disabled = false;
});

// While a search is running, show its newest results, but never while you are busy with the page
if ("running" in document.body.querySelector("#places").dataset) {
  setInterval(() => {
    const busy = document.activeElement.matches("input[type=search], select") || !$("map").hidden || limit > PAGE;
    if (!busy && !document.hidden) location.reload();
  }, 15000);
}

$("places").addEventListener("click", event => {
  if (!event.target.closest("a.name")) return;
  try {
    // The page of a business uses this to go to the previous and the next one
    sessionStorage.setItem("list", JSON.stringify({ title: document.title, back: location.pathname + location.search, ids: found.map(place => place.id) }));
  } catch { /* too long for this browser: then there is no previous and next */ }
});
recall();
show();
