"use strict";
// Save a status or a date as soon as you choose it. The other details of the business stay as they are
let queue = Promise.resolve();

async function save(field) {
  const { place, name, saved } = field.dataset, value = field.value;
  const said = document.getElementById("said");
  try {
    const answer = await fetch(`${document.body.dataset.root}/business/${place}`, { method: "POST", body: new URLSearchParams({ [field.name]: value }) });
    if (!answer.ok) throw new Error();
    field.dataset.saved = value;
    said.textContent = field.type === "date" ? `Saved. ${name}: ${value ? field.valueAsDate.toLocaleDateString("en-GB", { day: "numeric", month: "long", timeZone: "UTC" }) : "no date"}`
      : `Saved. ${name}: ${value || "not on my list"}${value === "contacted" ? ". Contact them again in 7 days, or change the date in My list" : ""}`;
    if (field.type === "date") field.nextElementSibling?.remove(); // "2 days late" is not true any more
    field.dispatchEvent(new CustomEvent("saved", { bubbles: true }));
  } catch {
    field.value = saved;
    said.textContent = `${name} was not saved. Is the app still running?`;
  }
  clearTimeout(said.timer);
  said.timer = setTimeout(() => { said.textContent = ""; }, 5000);
}

document.addEventListener("change", event => {
  const field = event.target.closest("[data-place]");
  if (!field) return;
  if (field.name === "status" && !field.value && !confirm(`Take ${field.dataset.name} off your list? Your notes about it are deleted too.`)) {
    field.value = field.dataset.saved;
    return;
  }
  queue = queue.then(() => save(field)); // one after the other, so the last choice wins
});
