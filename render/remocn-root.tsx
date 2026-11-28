// mibobo preview root: one composition per component named in the `names` input prop,
// rendered with the props the remocn docs preview starts from (simplified from jitter-audit-root).
import { type ComponentType, useEffect, useState } from "react";
import { AbsoluteFill, Composition, continueRender, delayRender, getInputProps, registerRoot } from "remotion";
import { getDefaults, resolveConfig, toProps } from "@/lib/customizer-config";
import registry from "@/registry/__index__";

const input = getInputProps() as { names?: string[] };

async function loadDefaults(name: string) {
  const config = await registry[name].loadConfig();
  const { controls } = resolveConfig(name, config);
  const values = getDefaults(controls);
  return { config, values, props: toProps(controls, values) };
}

function Cell({ name }: { name: string }) {
  const [Component, setComponent] = useState<ComponentType<Record<string, unknown>> | null>(null);
  const [props, setProps] = useState<Record<string, unknown>>({});
  const [handle] = useState(() => delayRender(`load ${name}`));
  useEffect(() => {
    Promise.all([registry[name].load(), loadDefaults(name)]).then(([m, loaded]) => {
      setProps(loaded.props);
      setComponent(() => m.default);
      continueRender(handle);
    });
  }, [name, handle]);
  return <AbsoluteFill>{Component ? <Component {...props} /> : null}</AbsoluteFill>;
}

function Root() {
  return (
    <>
      {(input.names ?? []).map((name) => (
        <Composition
          key={name}
          id={name}
          component={Cell}
          defaultProps={{ name }}
          durationInFrames={1}
          fps={30}
          width={1280}
          height={720}
          calculateMetadata={async () => {
            const { config, values } = await loadDefaults(name);
            return {
              // A preview needs the first few seconds, not a 40 s template: at most 10 s at 30 fps.
              durationInFrames: Math.min(Math.round(config.getDurationInFrames?.(values) ?? config.durationInFrames), Math.round(config.fps * 10)),
              fps: config.fps,
              width: config.compositionWidth,
              height: config.compositionHeight,
            };
          }}
        />
      ))}
    </>
  );
}

registerRoot(Root);
