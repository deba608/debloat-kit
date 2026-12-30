// Loaded before the page is drawn, so the wrong theme never flashes.
// A cookie remembers the choice because the page gets a new port, and so new storage, each time it starts.
{
  const chosen = /(?:^|; )debloat-theme=(dark|light)/.exec(document.cookie)?.[1];
  document.documentElement.dataset.theme = chosen || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
}
