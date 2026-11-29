// Runs before first paint so a saved theme never flashes the wrong colors. Later changes made in another tab, or by
// a report's own switch inside the viewer, arrive as storage events.
function applyTheme(value) {
  let mode = null;
  try {
    mode = JSON.parse(value);
  } catch {
    /* not a saved choice */
  }
  if (mode) document.documentElement.dataset.theme = mode;
  else delete document.documentElement.dataset.theme;
}
try {
  applyTheme(localStorage.getItem("bunko.theme"));
} catch {
  /* storage blocked: follow the system theme */
}
addEventListener("storage", (event) => {
  if (event.key === "bunko.theme") applyTheme(event.newValue);
});
