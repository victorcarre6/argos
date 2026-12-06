import type { Config } from "tailwindcss";

/**
 * Semantic color names kept for the components, backed by the « verre et mire »
 * tokens of `src/theme.css`. `<alpha-value>` keeps Tailwind opacity modifiers
 * working (`bg-success/15`) through color-mix.
 */
const ALIASES = {
  background: "var(--ground)",
  foreground: "var(--ink)",
  muted: "var(--surface)",
  "muted-foreground": "var(--muted)",
  secondary: "var(--surface)",
  "secondary-foreground": "var(--muted)",
  accent: "var(--surface)",
  brand: "var(--accent)",
  "brand-foreground": "var(--ground)",
  success: "var(--status-ok)",
  error: "var(--status-critical)",
  warning: "var(--status-warning)",
  "series-1": "var(--series-1)",
  "series-2": "var(--series-2)",
  "series-3": "var(--series-3)",
  "series-4": "var(--series-4)",
};

const colors: Record<string, string> = Object.fromEntries(
  Object.entries(ALIASES).map(([name, token]) => [
    name,
    `color-mix(in srgb, ${token} calc(<alpha-value> * 100%), transparent)`,
  ]),
);
colors.border = "rgb(var(--tint) / calc(<alpha-value> * 0.12))";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: { colors },
  },
  plugins: [],
} satisfies Config;
