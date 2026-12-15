import { defineConfig } from "tsup";

export default defineConfig({
  entry: ["src/index.ts"],
  format: ["esm", "cjs"],
  dts: true,
  sourcemap: true,
  clean: true,
  treeshake: true,
  target: "es2020",
  external: ["react", "react-native", "lucide-react-native", "expo-haptics", "expo-linear-gradient"],
  loader: { ".tsx": "tsx" },
});
