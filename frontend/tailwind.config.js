/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      fontFamily: {
        display: ['"Plus Jakarta Sans"', "system-ui", "sans-serif"],
        sans: ['"Plus Jakarta Sans"', "system-ui", "sans-serif"],
        mono: ['"IBM Plex Mono"', "ui-monospace", "monospace"],
      },
      colors: {
        ink: "#080c14",
        surface: "#0d1322",
        moss: "#1e1b4b",
        sage: "#10b981",
        gold: "#38bdf8",
        paper: "#f8fafc",
        clay: "#f43f5e",
      },
    },
  },
  plugins: [],
};
