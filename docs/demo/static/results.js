"use strict";
const $ = id => document.getElementById(id);
const places = JSON.parse($("data").textContent);
const PAGE = 50;
let limit = PAGE;

// The most useful ones first. The words come from score.py
const CHECKS = ["gone", "needs work", "only social media", "small fixes", "no website known", "could not check", "not checked", "fine"];
const rank = place => CHECKS.indexOf(place.website_check);
const refused = place => place.status === "do not contact";
places.sort((a, b) => refused(a) - refused(b) || rank(a) - rank(b) || b.website_points - a.website_points || a.name.localeCompare(b.name));

// Text from the map is only ever added as text, never as HTML
function add(parent, tag, text, className) {
  const element = parent.appendChild(document.createElement(tag));
  if (text) element.textContent = text;
  if (className) element.className = className;
  return element;
}
const page = place => `${document.body.dataset.root}/business/${place.id}`;
const number = value => value.toLocaleString("en-US");
const sign = check => `sign ${check.replaceAll(" ", "-")}`;

function addChoice(value, text, count) {
  const label = add($("checks"), "label", undefined, "choice");
  const input = add(label, "input");
  Object.assign(input, { type: "radio", name: "check", value, checked: !value });
  add(label, "span", `${text} ${number(count)}`);
}

function matches(place) {
  const check = document.querySelector("[name=check]:checked").value;
  const words = $("words").value.toLowerCase().split(/\s+/).filter(Boolean);
  const text = `${place.name} ${place.address} ${place.postcode}`.toLowerCase();
  return (!check || place.website_check === check) && words.every(word => text.includes(word))
    && !($("new").checked && place.status)
    && ["phone", "email"].every(detail => !$(detail).checked || place[detail]);
}

function addPlace(place) {
  const row = add($("places"), "li", undefined, "place");
  const who = add(row, "div");
  const name = add(add(who, "strong"), "a", place.name);
  name.href = page(place);
  add(who, "span", [place.address, place.postcode].filter(Boolean).join(", "), "muted");
  if (place.status) add(who, "span", `My list: ${place.status}`, refused(place) ? "sign gone" : "sign");
  const website = add(row, "div");
  add(website, "span", place.website_check, sign(place.website_check));
  add(website, "span", place.website_problems || place.note || place.remarks, "muted");
  const contact = add(row, "div");
  if (place.phone) add(contact, "span", place.phone);
  if (place.email) add(contact, "span", place.email);
  if (/^https?:\/\//i.test(place.website)) {
    const link = add(contact, "a", "Website");
    Object.assign(link, { href: place.website, target: "_blank", rel: "noopener noreferrer" });
    link.setAttribute("aria-label", `Website of ${place.name}`);
  }
}

function show() {
  const found = places.filter(matches);
  $("found").textContent = found.length
    ? `${number(found.length)} of ${number(places.length)} businesses` : "No business matches. Try fewer filters";
  $("places").replaceChildren();
  found.slice(0, limit).forEach(addPlace);
  $("more").hidden = found.length <= limit;
  if (map) drawMap(found);
}

// The map is loaded only when somebody wants to see it
const COLORS = { "gone": "#b3341f", "needs work": "#b3341f", "only social media": "#b97700", "small fixes": "#b97700", "fine": "#1c7a4e" };
let map, points;

function drawMap(found) {
  points.clearLayers();
  for (const place of found) {
    const popup = document.createElement("div");
    add(add(popup, "strong"), "a", place.name).href = page(place);
    add(popup, "div", place.website_check);
    L.circleMarker([place.latitude, place.longitude], {
      radius: 7, color: "#fff", weight: 1.5, fillOpacity: 0.95, fillColor: COLORS[place.website_check] || "#5f6b76",
    }).bindPopup(popup).addTo(points);
  }
}

$("show-map").addEventListener("click", event => {
  const open = $("map").hidden;
  $("map").hidden = !open;
  $("split").classList.toggle("open", open);
  event.target.textContent = open ? "Hide the map" : "Show the map";
  event.target.setAttribute("aria-expanded", open);
  if (!open) return;
  if (!map) {
    map = L.map("map", { preferCanvas: true });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    points = L.featureGroup().addTo(map);
    map.fitBounds(L.latLngBounds(places.map(place => [place.latitude, place.longitude])).pad(0.05));
  }
  map.invalidateSize();
  drawMap(places.filter(matches));
});

addChoice("", "All", places.length);
for (const check of CHECKS) {
  const count = places.filter(place => place.website_check === check).length;
  if (count) addChoice(check, check[0].toUpperCase() + check.slice(1), count);
}
$("filters").addEventListener("input", () => { limit = PAGE; show(); });
$("filters").addEventListener("submit", event => event.preventDefault());
$("more").addEventListener("click", () => { limit += PAGE; show(); });
show();
