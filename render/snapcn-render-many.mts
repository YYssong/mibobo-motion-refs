// Copied into a snapcn checkout as scripts/dev/mibobo-render-many.mts and run from there.
// Same bundle as snapcn's own scripts/dev/render-one.mts (dev-root: every registry component at its
// config defaults), but bundled once and rendered for every slug given:
//   node scripts/dev/mibobo-render-many.mts <out-dir> <slug> [slug...]
// Writes <out-dir>/<slug>.mp4; prints "OK <slug>" or "FAIL <slug> <reason>" per slug.
import { existsSync, mkdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { bundle } from "@remotion/bundler";
import { ensureBrowser, getCompositions, renderMedia } from "@remotion/renderer";
import { enableTailwind } from "@remotion/tailwind-v4";
import { tsconfigWebpackAlias } from "../tsconfig-webpack-alias.mts";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..", "..");
const [outDir, ...slugs] = process.argv.slice(2);
if (!outDir || slugs.length === 0) throw new Error("usage: mibobo-render-many.mts <out-dir> <slug>...");
mkdirSync(outDir, { recursive: true });

const tsAliases = tsconfigWebpackAlias(root);
const proBarrel = path.join(root, "registry", "snap-cn-pro", "__index__.tsx");
const proAlias = {
  name: "@/registry/snap-cn-pro/__index__",
  alias: existsSync(proBarrel) ? proBarrel : path.join(root, "src", "remotion", "no-pro.ts"),
  onlyModule: true,
};
await ensureBrowser();

const serveUrl = await bundle({
  entryPoint: path.join(root, "src", "remotion", "dev-entry.ts"),
  publicDir: path.join(root, "public"),
  ignoreRegisterRootWarning: true,
  webpackOverride: (raw) => {
    const config = enableTailwind(raw);
    const existing = Object.entries(config.resolve?.alias ?? {}).map(([name, alias]) => ({
      name: name.replace(/\$$/, ""),
      alias: alias as string,
      onlyModule: name.endsWith("$"),
    }));
    return { ...config, resolve: { ...config.resolve, alias: [proAlias, ...existing, ...tsAliases] } };
  },
});

const compositions = await getCompositions(serveUrl);
const maxFrames = Number(process.env.MAX_FRAMES) || 300;
for (const slug of slugs) {
  const composition = compositions.find((c) => c.id === slug);
  if (!composition) {
    console.log(`FAIL ${slug} no composition`);
    continue;
  }
  try {
    const last = Math.min(composition.durationInFrames, maxFrames) - 1;
    await renderMedia({
      serveUrl,
      composition,
      codec: "h264",
      crf: 20,
      pixelFormat: "yuv420p",
      audioCodec: null,
      outputLocation: path.join(outDir, `${slug}.mp4`),
      frameRange: [0, last],
      scale: Number(process.env.SCALE) || 0.5,
      concurrency: Number(process.env.REMOTION_CONCURRENCY) || 2,
      timeoutInMilliseconds: 60000,
    });
    console.log(`OK ${slug}`);
  } catch (e) {
    console.log(`FAIL ${slug} ${String(e instanceof Error ? e.message : e).split("\n")[0].slice(0, 160)}`);
  }
}
