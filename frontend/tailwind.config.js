/** @type {import('tailwindcss').Config} */
// Visual language carried over from the team's earlier prototype (fyp_project):
// Segoe UI, #f4f7fb canvas, dark gradient sidebar, blue gradient actions, 20px cards, pill badges.
// Theme-dependent colours are CSS variables (see src/index.css) so light/dark mode flips in one place.
const v = (name) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  darkMode: ["selector", '[data-theme="dark"]'],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Segoe UI"', "Arial", "system-ui", "sans-serif"],
      },
      colors: {
        ink: { DEFAULT: v("ink"), strong: v("ink-strong"), soft: v("ink-soft"), muted: v("ink-muted") },
        canvas: v("canvas"),
        surface: v("surface"),
        subtle: v("subtle"),
        hover: v("hover"),
        line: v("line"),
        brand: { DEFAULT: "#2563eb", dark: "#1d4ed8", bright: "#3b82f6", light: "#eff6ff" },
        positive: "#16a34a",
        severity: { low: "#16a34a", medium: "#d97706", high: "#dc2626", critical: "#991b1b" },
        sidebar: { from: "#0f172a", via: "#111827", to: "#1e293b", text: "#cbd5e1" },
      },
      borderRadius: { card: "20px", panel: "18px", login: "24px" },
      boxShadow: {
        card: "0 12px 28px rgba(15, 23, 42, 0.07)",
        topbar: "0 10px 28px rgba(15, 23, 42, 0.08)",
        login: "0 18px 40px rgba(15, 23, 42, 0.25)",
        glow: "0 8px 18px rgba(37, 99, 235, 0.25)",
        sidebar: "4px 0 18px rgba(0, 0, 0, 0.08)",
      },
      keyframes: {
        "fade-up": { from: { opacity: "0", transform: "translateY(18px)" }, to: { opacity: "1", transform: "translateY(0)" } },
        "fade-in": { from: { opacity: "0" }, to: { opacity: "1" } },
        "slide-in": { from: { opacity: "0", transform: "translateX(-24px)" }, to: { opacity: "1", transform: "translateX(0)" } },
        "pop-in": { from: { opacity: "0", transform: "translateY(30px) scale(0.96)" }, to: { opacity: "1", transform: "translateY(0) scale(1)" } },
      },
      animation: {
        "fade-up": "fade-up 0.45s ease-out both",
        "fade-in": "fade-in 0.6s ease-out both",
        "slide-in": "slide-in 0.5s ease-out both",
        "pop-in": "pop-in 0.5s ease-out both",
      },
    },
  },
  plugins: [],
};
