// mibobo preview build: turn every tsconfig `paths` entry into a webpack alias
// (remocn's own remotion.config.ts only lists the few its own roots need).
import fs from "node:fs";
import path from "node:path";
import { Config } from "@remotion/cli/config";

const raw = fs.readFileSync(path.join(process.cwd(), "tsconfig.json"), "utf8");
const json = JSON.parse(raw.replace(/^\s*\/\/.*$/gm, "").replace(/,(\s*[}\]])/g, "$1"));
const paths: Record<string, string[]> = json.compilerOptions?.paths ?? {};

const alias: Record<string, string> = {};
for (const [key, [target]] of Object.entries(paths)) {
  if (key === "@/*") continue;
  if (key.endsWith("/*")) alias[key.slice(0, -2)] = path.join(process.cwd(), target.slice(0, -2));
  else alias[`${key}$`] = path.join(process.cwd(), target);
}
// remocn's shadcn installs map `@/components/remocn/<name>` and `@/lib/remocn/<name>` to registry folders.
for (const reg of fs.readdirSync(path.join(process.cwd(), "registry"))) {
  const dir = path.join(process.cwd(), "registry", reg);
  if (!fs.statSync(dir).isDirectory()) continue;
  for (const name of fs.readdirSync(dir)) {
    for (const file of ["index.tsx", "index.ts"]) {
      const full = path.join(dir, name, file);
      if (!fs.existsSync(full)) continue;
      alias[`@/components/remocn/${name}$`] ??= full;
      alias[`@/lib/remocn/${name}$`] ??= full;
      break;
    }
  }
}

alias["@"] = process.cwd(); // last: webpack tries aliases in order
// exact matches (`$`) before folder prefixes, or `@/components/remocn` swallows `@/components/remocn/caret`
const ordered = Object.fromEntries([...Object.entries(alias).filter(([k]) => k.endsWith("$")), ...Object.entries(alias).filter(([k]) => !k.endsWith("$") && k !== "@"), ["@", alias["@"]]]);

Config.overrideWebpackConfig((config) => ({
  ...config,
  resolve: { ...config.resolve, alias: { ...(config.resolve?.alias ?? {}), ...ordered } },
}));
Config.setVideoImageFormat("jpeg");
