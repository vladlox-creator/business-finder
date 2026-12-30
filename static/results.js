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
// "Gone" alone could also mean the business
const label = check => ["gone", "fine"].includes(check) ? `website ${check}` : check;
const css = check => check.replaceAll(" ", "-");

function draw(parent, tag, attributes) {
  const element = parent.appendChild(document.createElementNS("http://www.w3.org/2000/svg", tag));
  for (const name in attributes) element.setAttribute(name, attributes[name]);
  return element;
}
function addIcon(parent, name) {
  draw(draw(parent, "svg", { class: "icon", "aria-hidden": "true" }), "use", { href: `${document.body.dataset.root}/static/icons.svg#${name}` });
}
const letters = name => name.replaceAll("&", " ").replaceAll("The ", "").split(/\s+/).filter(Boolean).slice(0, 2).map(word => word[0].toUpperCase()).join("");

function addChoice(value, text, count) {
  const label = add($("checks"), "label", undefined, "choice");
  const input = add(label, "input");
  Object.assign(input, { type: "radio", name: "check", value, checked: !value });
  const button = add(label, "span");
  if (value) add(button, "i", undefined, `dot ${css(value)}`);
  button.append(`${text} `);
  add(button, "b", number(count));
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
  add(row, "span", letters(place.name), `tile ${css(place.website_check)}`).setAttribute("aria-hidden", "true");
  const who = add(row, "div");
  const name = add(add(who, "strong"), "a", place.name);
  name.href = page(place);
  add(who, "span", [place.address, place.postcode].filter(Boolean).join(", "), "muted");
  const website = add(row, "div");
  const sign = add(website, "span", undefined, `sign ${css(place.website_check)}`);
  addIcon(sign, css(place.website_check));
  sign.append(label(place.website_check));
  const gone = place.website_check === "gone";
  add(website, "span", gone ? "maybe the business is closed too" : place.website_problems || place.note || place.remarks, "muted");
  const contact = add(row, "div", undefined, "contact");
  for (const [icon, text] of [["phone", place.phone], ["mail", place.email]]) {
    if (!text) continue;
    const line = add(contact, "span");
    addIcon(line, icon);
    add(line, "span", text);
  }
  if (place.status) {
    const line = add(contact, "span", undefined, refused(place) ? "due" : "listed");
    addIcon(line, "list");
    add(line, "span", `My list: ${place.status}`);
  }
  if (gone && place.website) {
    add(contact, "span", `Old address: ${place.website.replace(/^https?:\/\/|\/.*$/gi, "")}`, "muted");
  } else if (/^https?:\/\//i.test(place.website)) {
    const line = add(contact, "span");
    addIcon(line, "globe");
    const link = add(line, "a", "Open website");
    Object.assign(link, { href: place.website, target: "_blank", rel: "noopener noreferrer" });
    link.setAttribute("aria-label", `Open website of ${place.name}`);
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

// The app opens the map by itself if there is room. In the demo it waits for a click, because it loads from another website
const COLORS = { "gone": "#a92c12", "needs work": "#d14f2e", "only social media": "#c9760f", "small fixes": "#c9960f", "fine": "#2c8559" };
let map, points;

function drawMap(found) {
  points.clearLayers();
  for (const place of found) {
    const popup = document.createElement("div");
    add(add(popup, "strong"), "a", place.name).href = page(place);
    add(popup, "div", label(place.website_check));
    L.circleMarker([place.latitude, place.longitude], {
      radius: 7, color: "#fff", weight: 1.5, fillOpacity: 0.95, fillColor: COLORS[place.website_check] || "#5f6b76",
    }).bindPopup(popup).addTo(points);
  }
}

function openMap() {
  $("map").replaceChildren();
  $("map").classList.add("open");
  map = L.map("map", { preferCanvas: true });
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  points = L.featureGroup().addTo(map);
  if (places.length) map.fitBounds(L.latLngBounds(places.map(place => [place.latitude, place.longitude])).pad(0.05));
  drawMap(places.filter(matches));
}
$("show-map").addEventListener("click", openMap);

addChoice("", "All", places.length);
let x = 0;
for (const check of CHECKS) {
  const count = places.filter(place => place.website_check === check).length;
  if (!count) continue;
  const text = label(check);
  addChoice(check, text[0].toUpperCase() + text.slice(1), count);
  const width = count * 100 / places.length;
  draw($("bar"), "rect", { class: css(check), x, width, height: 4 });
  x += width;
}
$("filters").addEventListener("input", () => { limit = PAGE; show(); });
$("filters").addEventListener("submit", event => event.preventDefault());
$("more").addEventListener("click", () => { limit += PAGE; show(); });
show();
if (!document.querySelector(".demo") && matchMedia("(min-width: 1000px)").matches) openMap();
