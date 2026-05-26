import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        ink: "#15171a",
        panel: "#f7f8fa",
        line: "#d9dee7",
        accent: "#2563eb",
        mint: "#0f766e",
        amber: "#b45309",
      },
      boxShadow: {
        soft: "0 14px 40px rgba(21, 23, 26, 0.08)",
      },
    },
  },
  plugins: [],
};

export default config;
