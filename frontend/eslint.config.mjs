import next from "eslint-config-next";

const config = [
  ...next,
  { ignores: [".next/**", "node_modules/**", "next-env.d.ts"] },
  {
    rules: {
      // Allow setState in effects for data fetching patterns
      "react-hooks/set-state-in-effect": "off",
      // Allow manual memoization alongside React Compiler
      "react-hooks/preserve-manual-memoization": "off",
    },
  },
];
export default config;
