"use strict";
// Ask the app every two seconds how the search is going, and load the page again when it has ended
const box = document.getElementById("progress");

async function update() {
  try {
    const state = await (await fetch(`${document.body.dataset.root}/progress`)).json();
    if (!state.running) return location.reload();
    const count = state.message === "Stopping" ? "..." : state.total ? `: ${state.done} of ${state.total}` : "";
    document.getElementById("message").textContent = state.message + count;
    document.getElementById("time").textContent = state.time;
    const list = document.getElementById("list");
    list.hidden = !state.search;
    list.href = `${document.body.dataset.root}/search/${state.search}`;
    const bar = document.getElementById("bar");
    if (state.total) { bar.max = state.total; bar.value = state.done; } else bar.removeAttribute("value");
  } catch {
    document.getElementById("message").textContent = "The app does not answer. Is it still running?";
  }
  setTimeout(update, 2000);
}
if (box && "running" in box.dataset) update();
