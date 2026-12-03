import React from "react";
import { Composition } from "remotion";
import { Captions, CaptionProps, defaultProps } from "./Captions";

// Satu komposisi: lapisan caption transparan seukuran video keluaran. Ukuran, fps dan durasi datang dari
// props yang ditulis Python (clipper/subtitles/motion.py), jadi satu bundle melayani semua klip.
export const Root: React.FC = () => (
  <Composition
    id="Captions"
    component={Captions}
    defaultProps={defaultProps}
    width={1080}
    height={1920}
    fps={30}
    durationInFrames={90}
    calculateMetadata={({ props }: { props: CaptionProps }) => ({
      width: props.width,
      height: props.height,
      fps: props.fps,
      durationInFrames: Math.max(1, Math.round(props.duration * props.fps)),
    })}
  />
);
