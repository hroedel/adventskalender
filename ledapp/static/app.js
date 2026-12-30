"use strict";
// Farben und Regler speichern sofort. Die Seite wird dabei nur ausgetauscht,
// damit sie nicht nach oben springt.
document.addEventListener("input", (e) => {
  if (e.target.type === "range") e.target.form.querySelector("output").textContent = e.target.value;
});

document.addEventListener("change", (e) => {
  if ("autosubmit" in e.target.dataset) e.target.form.requestSubmit();
});

document.addEventListener("submit", async (e) => {
  e.preventDefault();
  const message = document.getElementById("message");
  try {
    const res = await fetch(e.target.action, { method: "POST", body: new URLSearchParams(new FormData(e.target, e.submitter)) });
    const page = new DOMParser().parseFromString(await res.text(), "text/html");
    message.hidden = res.ok;
    if (res.ok) {
      document.querySelector("main").replaceWith(page.querySelector("main"));
      document.title = page.title;
      if (res.url !== location.href) {
        history.pushState(null, "", res.url);
        scrollTo(0, 0);
      }
    } else {
      message.textContent = page.getElementById("error-text")?.textContent ?? `Fehler ${res.status}`;
    }
  } catch {
    message.hidden = false;
    message.textContent = "Nicht gespeichert. Der Raspberry Pi ist nicht erreichbar.";
  }
});

addEventListener("popstate", () => location.reload());
