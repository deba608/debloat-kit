// Debloat Kit website: point each visitor at the download for the computer they are on.
// All downloads start equal; only a recognised system gets highlighted.

function dkSystem() {
  const ua = navigator.userAgent;
  const platform = (navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform || "";
  if (/Android/i.test(ua)) return "android";
  if (/iPhone|iPad|iPod/i.test(ua)) return "phone";
  if (/Win/i.test(platform)) return "windows";
  if (/Mac/i.test(platform)) return "mac";
  if (/Linux|X11|CrOS/i.test(platform) || /Linux/i.test(ua)) return "linux";
  return "";
}

function dkMatchDownloads() {
  const system = dkSystem();
  for (const group of document.querySelectorAll("[data-dk-get]")) {
    const items = [...group.querySelectorAll("[data-os]")];
    if (items.some((item) => item.dataset.os === system)) {
      for (const item of items) {
        const own = item.dataset.os === system;
        item.toggleAttribute("data-current", own);
        if (item.classList.contains("dk-get__option")) item.classList.toggle("dk-get__option--primary", own);
        if (item.classList.contains("dk-button")) item.classList.toggle("dk-button--primary", own);
      }
    }
    for (const note of group.querySelectorAll("[data-dk-for]")) {
      note.hidden = note.dataset.dkFor !== system;
    }
  }
}

// Material swaps pages without reloading; document$ fires for each page it shows.
if (window.document$) {
  window.document$.subscribe(dkMatchDownloads);
} else {
  document.addEventListener("DOMContentLoaded", dkMatchDownloads);
}

// Clicking a suggested search term fills the query and runs Material's search.
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-dk-search-term]");
  if (!button) return;
  const input = button.closest(".md-search")?.querySelector(".md-search__input");
  if (!input) return;
  input.value = button.dataset.dkSearchTerm;
  input.focus();
  input.dispatchEvent(new Event("keyup", { bubbles: true }));
  input.dispatchEvent(new Event("input", { bubbles: true }));
});
