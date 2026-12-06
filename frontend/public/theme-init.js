// Apply the saved theme before first paint (no inline script, so a strict CSP can be used).
try {
  if (localStorage.getItem("spp-theme") === "dark") document.documentElement.dataset.theme = "dark";
} catch (e) {
  /* storage unavailable: default light theme */
}
