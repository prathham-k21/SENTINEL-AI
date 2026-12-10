/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        canvas: "#090d16",
        surface: "#101726",
        panel: "#151e30",
        borderSubtle: "#1f2a40",
      },
    },
  },
  plugins: [],
};
