/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{vue,ts}"],
  theme: {
    extend: {
      colors: {
        night: "#0b1020",
        dusk: "#161b2e",
        moon: "#e6e1c5",
        shadow: "#7c3aed",
        blood: "#b91c1c",
      },
    },
  },
  plugins: [],
};
