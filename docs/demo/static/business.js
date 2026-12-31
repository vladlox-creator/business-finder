"use strict";
// The list remembers what it showed, so you can go through it one by one
const crumb = document.querySelector(".crumb");
const address = id => `${document.body.dataset.root}/business/${id}`;
let list;
try { list = JSON.parse(sessionStorage.getItem("list")); } catch { /* the page works without it */ }
const index = list ? list.ids.indexOf(crumb.dataset.id) : -1;
if (index >= 0) {
  const back = document.getElementById("back");
  back.textContent = list.title;
  back.href = list.back;
  document.getElementById("where").textContent = `${(index + 1).toLocaleString("en-US")} of ${list.ids.length.toLocaleString("en-US")}`;
  for (const [name, id] of [["previous", list.ids[index - 1]], ["next", list.ids[index + 1]]]) {
    if (id) document.getElementById(name).href = address(id); // without an address it is only text
  }
  document.getElementById("pager").hidden = false;
}

document.querySelector(".paste form")?.addEventListener("submit", event => { // it opens several pages of the website
  event.submitter.textContent = "Checking...";
  event.submitter.disabled = true;
  document.getElementById("wait").textContent = "This can take half a minute";
});

const status = document.querySelector("select[name=status]"), next = document.querySelector("input[name=next_contact]");
status?.addEventListener("change", () => { // suggest a date, so nobody is forgotten
  if (status.value !== "contacted" || next.value) return;
  const day = new Date();
  day.setDate(day.getDate() + 7);
  next.value = [day.getFullYear(), day.getMonth() + 1, day.getDate()].map(part => String(part).padStart(2, "0")).join("-");
});

const copy = document.getElementById("copy");
copy?.addEventListener("click", async () => {
  const facts = [copy.dataset.website, ...[...document.querySelectorAll(".proof li")].map(item => [...item.children].map(part => part.textContent.trim()).join(". ")),
    document.getElementById("checked")?.textContent].filter(Boolean);
  try {
    await navigator.clipboard.writeText([document.querySelector("h1").textContent, ...facts].join("\n"));
    copy.textContent = "Copied";
  } catch {
    copy.textContent = "Your browser did not allow it";
  }
});
