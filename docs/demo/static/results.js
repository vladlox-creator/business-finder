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
const page = place => `${document.body.dataset.root}/business/${place.id}`;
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

function matches(place) {
  const words = $("words").value.toLowerCase().split(/\s+/).filter(Boolean);
  const text = `${place.name} ${place.address} ${place.postcode}`.toLowerCase();
  return inGroup(place) && words.every(word => text.includes(word))
    && (!$("reason").value || place.website_check === $("reason").value)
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
  const who = add(row, "td");
  add(who, "a", place.name, "name").href = page(place);
  add(who, "span", [place.address, place.postcode].filter(Boolean).join(", "), "muted");
  const why = add(row, "td", undefined, place.tone);
  add(why, "b", place.reason);
  add(why, "span", place.detail, "muted").after(" ");
  if (place.look && place.group !== "skipped") {
    Object.assign(add(why, "a", "Search the web"), { href: place.look, target: "_blank", rel: "noopener noreferrer" })
      .setAttribute("aria-label", `Search the web for ${place.name}`);
  }
  const contact = add(row, "td", undefined, "contact");
  if (place.status !== "do not contact") {
    addContact(contact, "phone", place.phone, "Call", place.call);
    addContact(contact, "mail", place.email, "Write", place.write);
  }
  const status = $("status").content.firstElementChild.cloneNode(true);
  Object.assign(status.dataset, { place: place.id, name: place.name, saved: place.status });
  status.setAttribute("aria-label", `Status of ${place.name}`);
  status.value = place.status;
  add(row, "td").append(status);
}

function showRows() {
  $("places").tBodies[0].replaceChildren();
  $("places").hidden = !found.length;
  found.slice(0, limit).forEach(addPlace);
  $("more").hidden = found.length <= limit;
}

// What the reasons are, in the order of the list
const REASONS = {
  broken: "with a broken website", "needs work": "with a website problem", gone: "with a website that is gone",
  "only on another platform": "only on another platform", "no website known": "without a website on the map",
};

function countReasons() {
  return Object.entries(REASONS).map(([check, text]) => [found.filter(place => place.website_check === check).length, text])
    .filter(([count]) => count).map(([count, text]) => `${number(count)} ${text}`).join(", ");
}

function show() {
  limit = PAGE;
  found = places.filter(matches);
  const reasons = group() === "ready" || group() === "no contact" ? countReasons() : "";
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
  for (const id of ["words", "reason", "contact"]) if ($(id).value) filters.set(id, $(id).value);
  if ($("new").checked) filters.set("new", "1");
  history.replaceState(null, "", `?${filters}`);
}

function recall() {
  const filters = new URLSearchParams(location.search);
  const tab = [...document.getElementsByName("group")].find(one => (one.value || "all") === filters.get("tab"));
  if (tab) tab.checked = true;
  fillReasons();
  for (const id of ["words", "reason", "contact"]) $(id).value = filters.get(id) || "";
  for (const id of ["reason", "contact"]) if (!$(id).value) $(id).value = "";  // an unknown choice in the address
  $("new").checked = filters.has("new");
}
addEventListener("pageshow", event => { if (event.persisted) location.reload(); });

// The map loads from another website, so it waits for a click
const COLORS = { bad: "#a5280f", warn: "#b06f00" };
let map, points;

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
  for (const place of found) {
    const popup = document.createElement("div");
    add(popup, "a", place.name, "name").href = page(place);
    L.circleMarker([place.latitude, place.longitude], {
      radius: 7, color: "#fff", weight: 1.5, fillOpacity: 0.95, fillColor: COLORS[place.tone] || "#55625f",
    }).bindPopup(popup).on("click", () => mark(place)).addTo(points);
  }
  if (found.length) map.fitBounds(points.getBounds(), { padding: [24, 24], maxZoom: 16, animate: false });
}

$("show-map").addEventListener("click", () => {
  const open = $("map").hidden;
  $("map").hidden = !open;
  $("show-map").setAttribute("aria-expanded", open);
  if (map || !open) return map?.invalidateSize();
  map = L.map("map", { preferCanvas: true }).setView([0, 0], 1);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  points = L.featureGroup().addTo(map);
  drawMap();
});

$("more-filters").addEventListener("click", () => {
  const open = $("other-filters").classList.toggle("open");
  $("more-filters").setAttribute("aria-expanded", open);
});
$("filters").addEventListener("input", event => { if (event.target.name === "group") fillReasons(); show(); });
$("filters").addEventListener("submit", event => event.preventDefault());
$("more").addEventListener("click", () => { limit += PAGE; showRows(); });
document.addEventListener("saved", event => {
  places.find(place => place.id === event.target.dataset.place).status = event.target.value;
});
// The page of a business uses this to go to the previous and the next one
$("places").addEventListener("click", event => {
  if (!event.target.closest("a.name")) return;
  try {
    sessionStorage.setItem("list", JSON.stringify({ title: document.title, back: location.pathname + location.search, ids: found.map(place => place.id) }));
  } catch { /* too long for this browser: then there is no previous and next */ }
});
recall();
show();
