"use strict";
// Save a status as soon as you choose it. The notes and the date of the business stay as they are
let queue = Promise.resolve();

async function saveStatus(select) {
  const { place, name, saved } = select.dataset, status = select.value;
  const said = document.getElementById("said");
  try {
    const answer = await fetch(`${document.body.dataset.root}/business/${place}`, { method: "POST", body: new URLSearchParams({ status }) });
    if (!answer.ok) throw new Error();
    select.dataset.saved = status;
    said.textContent = `Saved. ${name}: ${status || "not on my list"}`;
    select.dispatchEvent(new CustomEvent("saved", { bubbles: true }));
  } catch {
    select.value = saved;
    said.textContent = `${name} was not saved. Is the app still running?`;
  }
  clearTimeout(said.timer);
  said.timer = setTimeout(() => { said.textContent = ""; }, 5000);
}

document.addEventListener("change", event => {
  const select = event.target.closest("[data-place]");
  if (!select) return;
  if (!select.value && !confirm(`Take ${select.dataset.name} off your list? Your notes about it are deleted too.`)) {
    select.value = select.dataset.saved;
    return;
  }
  queue = queue.then(() => saveStatus(select)); // one after the other, so the last choice wins
});
