import React from 'react';
import { Composition, registerRoot } from 'remotion';
import { VideoComposition } from './VideoComposition.jsx';

const RemotionRoot = () => {
  return (
    <Composition
      id="MainVideo"
      component={VideoComposition}
      durationInFrames={900}
      fps={30}
      width={1920}
      height={1080}
      defaultProps={{
        width: 1920,
        height: 1080,
        fps: 30,
        durationInFrames: 900,
        format: 'long',
        channelName: 'Beyond Known',
        palette: {
          bg: '#07090F',
          surface: '#111622',
          text_primary: '#F8FAFC',
          accent: '#F5B82E',
          secondary: '#38BDF8',
        },
        scenes: [],
        words: [],
      }}
      calculateMetadata={({ props }) => ({
        durationInFrames: Math.max(90, Number(props.durationInFrames) || 900),
        width: Number(props.width) || 1920,
        height: Number(props.height) || 1080,
        fps: Number(props.fps) || 30,
      })}
    />
  );
};

registerRoot(RemotionRoot);