import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        base: {
          950: "#0a0d10",
          900: "#0f1317",
          800: "#161b20",
          700: "#1f262d",
          600: "#2a333c",
          500: "#3d4750",
          400: "#5c6670",
          300: "#8a929a",
          200: "#b8bfc5",
          100: "#e4e7ea",
        },
        signal: {
          teal: "#3ba7a0",
          amber: "#c98a3a",
          red: "#c05545",
          blue: "#4a7fb5",
          green: "#4f9d6e",
        },
      },
      fontFamily: {
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
        sans: [
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "Inter",
          "sans-serif",
        ],
      },
      fontSize: {
        xxs: ["0.6875rem", { lineHeight: "1rem", letterSpacing: "0.02em" }],
      },
    },
  },
  plugins: [],
};

export default config;
