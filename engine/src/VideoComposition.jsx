import React from 'react';
import {
  AbsoluteFill,
  Easing,
  Img,
  OffthreadVideo,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';

const FONT_SANS = 'DejaVu Sans, Inter, system-ui, sans-serif';
const FONT_MONO = 'DejaVu Sans Mono, monospace';
const CROSSFADE_FRAMES = 8;

const DustMotes = ({ accent, isLandscape }) => {
  const frame = useCurrentFrame();
  const count = isLandscape ? 14 : 10;
  const dots = Array.from({ length: count }, (_, i) => ({
    x: (i * 173 + 29) % 100,
    yBase: (i * 97 + 13) % 100,
    size: 2 + (i % 3) * 2,
    speed: 0.032 + (i % 4) * 0.011,
    op: 0.05 + (i % 3) * 0.04,
  }));
  return (
    <AbsoluteFill style={{ pointerEvents: 'none', overflow: 'hidden' }}>
      {dots.map((d, idx) => {
        const y = ((d.yBase - frame * d.speed + 120) % 120) - 10;
        return (
          <div
            key={idx}
            style={{
              position: 'absolute',
              left: d.x + '%',
              top: y + '%',
              width: d.size,
              height: d.size,
              borderRadius: '50%',
              backgroundColor: idx % 3 === 0 ? accent : '#FFFFFF',
              opacity: d.op,
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};

// True overlapping crossfade: outgoing scene stays 100% opaque underneath while incoming scene fades 0 -> 1 over it (ZERO black flashes!)
const SceneTransition = ({ children, transition, isFirst }) => {
  const frame = useCurrentFrame();
  if (isFirst) return <AbsoluteFill>{children}</AbsoluteFill>;
  const t = transition || 'fade';
  const fadeIn = t === 'cut' ? 1 : interpolate(frame, [0, CROSSFADE_FRAMES], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  let transform = 'none';
  if (t === 'whip_pan') {
    const x = interpolate(frame, [0, CROSSFADE_FRAMES], [60, 0], { extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
    transform = 'translateX(' + x + 'px)';
  } else if (t === 'slide_up') {
    const y = interpolate(frame, [0, CROSSFADE_FRAMES], [42, 0], { extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
    transform = 'translateY(' + y + 'px)';
  } else if (t === 'zoom_punch') {
    const s = interpolate(frame, [0, CROSSFADE_FRAMES], [1.08, 1.0], { extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
    transform = 'scale(' + s + ')';
  }
  return <AbsoluteFill style={{ opacity: fadeIn, transform }}>{children}</AbsoluteFill>;
};

// Pure, clean full-screen cinematic visual — ZERO on-screen title cards, ZERO chapter banners, ZERO stat boxes!
const VisualBackdrop = ({ scene, durFrames, palette, isLandscape }) => {
  const frame = useCurrentFrame();
  const progress = Math.min(1, frame / Math.max(1, durFrames));
  const motion = scene.camera_motion || 'push_in';
  let scale = 1.06;
  let tx = 0;
  let ty = 0;
  if (motion === 'push_in') scale = interpolate(progress, [0, 1], [1.0, 1.12], { easing: Easing.inOut(Easing.sin) });
  else if (motion === 'pull_out') scale = interpolate(progress, [0, 1], [1.13, 1.01], { easing: Easing.inOut(Easing.sin) });
  else if (motion === 'pan_left') { scale = 1.12; tx = interpolate(progress, [0, 1], [34, -34], { easing: Easing.inOut(Easing.sin) }); }
  else if (motion === 'pan_right') { scale = 1.12; tx = interpolate(progress, [0, 1], [-34, 34], { easing: Easing.inOut(Easing.sin) }); }
  else if (motion === 'pan_up') { scale = 1.13; ty = interpolate(progress, [0, 1], [28, -28], { easing: Easing.inOut(Easing.sin) }); }
  else if (motion === 'snap_zoom') scale = interpolate(progress, [0, 0.16, 1], [1.0, 1.13, 1.17], { easing: Easing.out(Easing.cubic) });

  return (
    <AbsoluteFill style={{ backgroundColor: palette.bg, overflow: 'hidden' }}>
      {scene.videoFile ? (
        <OffthreadVideo
          src={staticFile(scene.videoFile)}
          muted
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            transform: 'scale(1.03)',
            filter: 'contrast(1.07) saturate(0.95) brightness(0.90)',
          }}
        />
      ) : scene.imageFile ? (
        <Img
          src={staticFile(scene.imageFile)}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            transform: 'scale(' + scale + ') translate(' + tx + 'px,' + ty + 'px)',
            filter: 'contrast(1.07) saturate(1.02) brightness(0.93)',
          }}
        />
      ) : (
        <AbsoluteFill style={{ background: 'radial-gradient(circle at 50% 35%, #1A2234 0%, ' + palette.bg + ' 78%)' }} />
      )}
      <AbsoluteFill
        style={{
          background: isLandscape
            ? 'linear-gradient(180deg, rgba(6,8,14,0.22) 0%, rgba(6,8,14,0.04) 48%, rgba(6,8,14,0.72) 100%)'
            : 'linear-gradient(180deg, rgba(6,8,14,0.34) 0%, rgba(6,8,14,0.06) 46%, rgba(6,8,14,0.80) 100%)',
        }}
      />
      <DustMotes accent={palette.accent} isLandscape={isLandscape} />
    </AbsoluteFill>
  );
};

const ShortsKaraokeSubtitles = ({ words, accent }) => {
  const frame = useCurrentFrame();
  const groups = React.useMemo(() => {
    if (!words || !words.length) return [];
    const out = [];
    let cur = [];
    for (let i = 0; i < words.length; i++) {
      const w = words[i];
      const sceneChanged = cur.length > 0 && w.sceneIdx !== undefined && cur[0].sceneIdx !== w.sceneIdx;
      if (sceneChanged || cur.length >= 3) {
        out.push({ start: cur[0].startFrame, end: cur[cur.length - 1].endFrame, items: cur });
        cur = [];
      }
      cur.push(w);
    }
    if (cur.length) out.push({ start: cur[0].startFrame, end: cur[cur.length - 1].endFrame, items: cur });
    return out;
  }, [words]);
  if (!groups.length) return null;

  const active = groups.find((g) => frame >= g.start - 1 && frame <= g.end + 2);
  if (!active) return null;
  const local = Math.max(0, frame - active.start);
  const sc = interpolate(local, [0, 3], [0.94, 1], { extrapolateRight: 'clamp' });
  return (
    <div style={{ position: 'absolute', left: 52, right: 52, bottom: 290, display: 'flex', justifyContent: 'center', pointerEvents: 'none', zIndex: 50 }}>
      <div
        style={{
          transform: 'scale(' + sc + ')',
          backgroundColor: 'rgba(7,9,15,0.88)',
          border: '1.5px solid rgba(255,255,255,0.16)',
          padding: '15px 32px',
          borderRadius: 20,
          fontFamily: FONT_SANS,
          fontSize: 50,
          fontWeight: 900,
          textAlign: 'center',
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'center',
          alignItems: 'baseline',
          columnGap: 22,
          rowGap: 10,
        }}
      >
        {active.items.map((wItem, wi) => {
          const isSpoken = frame >= wItem.startFrame && frame <= wItem.endFrame + 1;
          return (
            <span
              key={wi}
              style={{
                color: isSpoken ? accent : '#F8FAFC',
                transform: isSpoken ? 'translateY(-4px)' : 'translateY(0px)',
                textShadow: isSpoken ? ('0 0 22px ' + accent + ', 0 4px 14px rgba(0,0,0,0.95)') : '0 4px 14px rgba(0,0,0,0.95)',
                display: 'inline-block',
                whiteSpace: 'pre',
              }}
            >
              {wItem.text}
            </span>
          );
        })}
      </div>
    </div>
  );
};

const LongFormDocumentaryCaptions = ({ words, accent }) => {
  const frame = useCurrentFrame();
  const groups = React.useMemo(() => {
    if (!words || !words.length) return [];
    const out = [];
    let cur = [];
    for (let i = 0; i < words.length; i++) {
      const w = words[i];
      const sceneChanged = cur.length > 0 && w.sceneIdx !== undefined && cur[0].sceneIdx !== w.sceneIdx;
      const endsSentence = cur.length >= 4 && /[.!?]$/.test(cur[cur.length - 1].text || '');
      if (sceneChanged || endsSentence || cur.length >= 9) {
        out.push({ start: cur[0].startFrame, end: cur[cur.length - 1].endFrame, items: cur });
        cur = [];
      }
      cur.push(w);
    }
    if (cur.length) out.push({ start: cur[0].startFrame, end: cur[cur.length - 1].endFrame, items: cur });
    return out;
  }, [words]);
  if (!groups.length) return null;

  const active = groups.find((g) => frame >= g.start - 1 && frame <= g.end + 2);
  if (!active) return null;
  return (
    <div style={{ position: 'absolute', left: 140, right: 140, bottom: 52, display: 'flex', justifyContent: 'center', pointerEvents: 'none', zIndex: 50 }}>
      <div
        style={{
          backgroundColor: 'rgba(6,8,14,0.78)',
          border: '1px solid rgba(255,255,255,0.12)',
          padding: '12px 28px',
          borderRadius: 12,
          fontFamily: FONT_SANS,
          fontSize: 34,
          fontWeight: 700,
          lineHeight: 1.32,
          textAlign: 'center',
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'center',
          columnGap: 12,
          rowGap: 6,
          maxWidth: 1520,
        }}
      >
        {active.items.map((wItem, wi) => {
          const isSpoken = frame >= wItem.startFrame && frame <= wItem.endFrame + 2;
          return (
            <span
              key={wi}
              style={{
                color: isSpoken ? accent : '#F1F5F9',
                textShadow: '0 2px 10px rgba(0,0,0,0.95)',
                whiteSpace: 'pre',
              }}
            >
              {wItem.text}
            </span>
          );
        })}
      </div>
    </div>
  );
};

export const VideoComposition = (props) => {
  const frame = useCurrentFrame();
  const { width, height, durationInFrames } = useVideoConfig();
  const isLandscape = width > height;
  const scenes = props.scenes || [];
  const palette = props.palette || {
    bg: '#07090F',
    surface: '#111622',
    text_primary: '#F8FAFC',
    accent: '#F5B82E',
    secondary: '#38BDF8',
  };
  const activeIdx = Math.max(0, scenes.findIndex((s) => frame >= s.startFrame && frame < s.endFrame));

  return (
    <AbsoluteFill style={{ backgroundColor: palette.bg }}>
      {scenes.map((sc, idx) => {
        const isLast = idx === scenes.length - 1;
        const nextStart = !isLast ? Math.max(sc.endFrame, scenes[idx + 1].startFrame) : Math.max(sc.endFrame, durationInFrames);
        // Overlap consecutive scenes by CROSSFADE_FRAMES so outgoing image stays 100% opaque underneath incoming crossfade (ZERO black flashes!)
        const dur = Math.max(15, (nextStart - sc.startFrame) + (isLast ? 0 : CROSSFADE_FRAMES));
        return (
          <Sequence key={idx} from={sc.startFrame} durationInFrames={dur}>
            <SceneTransition transition={sc.transition} isFirst={idx === 0}>
              <VisualBackdrop scene={sc} durFrames={dur} palette={palette} isLandscape={isLandscape} />
            </SceneTransition>
          </Sequence>
        );
      })}
      <AbsoluteFill style={{ pointerEvents: 'none', boxShadow: isLandscape ? 'inset 0 0 200px rgba(0,0,0,0.58)' : 'inset 0 0 160px rgba(0,0,0,0.62)' }} />
      {!isLandscape && scenes.length >= 3 && (
        <div style={{ position: 'absolute', top: 74, left: 56, right: 56, display: 'flex', gap: 8, zIndex: 40 }}>
          {scenes.map((_, i) => (
            <div key={i} style={{ flex: 1, height: 6, borderRadius: 99, backgroundColor: i <= activeIdx ? palette.accent : 'rgba(255,255,255,0.18)' }} />
          ))}
        </div>
      )}
      {isLandscape && (
        <div style={{ position: 'absolute', top: 36, right: 60, fontFamily: FONT_MONO, fontSize: 17, fontWeight: 700, color: 'rgba(248,250,252,0.28)', letterSpacing: '0.14em', zIndex: 40 }}>
          {String(props.channelName || 'BEYOND KNOWN').toUpperCase()}
        </div>
      )}
      {isLandscape ? (
        <LongFormDocumentaryCaptions words={props.words} accent={palette.accent} />
      ) : (
        <ShortsKaraokeSubtitles words={props.words} accent={palette.accent} />
      )}
    </AbsoluteFill>
  );
};