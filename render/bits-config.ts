import path from "node:path";
import { Config } from "@remotion/cli/config";
Config.setVideoImageFormat("jpeg");
Config.overrideWebpackConfig((c) => ({ ...c, resolve: { ...c.resolve, alias: { ...(c.resolve?.alias ?? {}), "remotion-bits$": path.join(process.cwd(), "../src/index.ts") } } }));
