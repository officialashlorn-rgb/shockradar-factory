import React from 'react';
import {
  AbsoluteFill,
  Easing,
  Img,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';

const FONT_SANS = 'DejaVu Sans, Inter, system-ui, sans-serif';
const FONT_SERIF = 'DejaVu Serif, Georgia, serif';
const FONT_MONO = 'DejaVu Sans Mono, monospace';

const DustMotes = ({ accent, isLandscape }) => {
  const frame = useCurrentFrame();
  const count = isLandscape ? 16 : 12;
  const dots = Array.from({ length: count }, (_, i) => ({
    x: (i * 173 + 29) % 100,
    yBase: (i * 97 + 13) % 100,
    size: 2 + (i % 3) * 2,
    speed: 0.035 + (i % 4) * 0.012,
    op: 0.06 + (i % 3) * 0.05,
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

const SceneTransition = ({ children, durFrames, transition }) => {
  const frame = useCurrentFrame();
  const t = transition || 'fade';
  const fadeIn = interpolate(frame, [0, 7], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const fadeOut = interpolate(frame, [Math.max(8, durFrames - 6), durFrames], [1, 0.88], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  let transform = 'none';
  if (t === 'whip_pan') {
    const x = interpolate(frame, [0, 8], [75, 0], { extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
    transform = 'translateX(' + x + 'px)';
  } else if (t === 'slide_up') {
    const y = interpolate(frame, [0, 8], [55, 0], { extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
    transform = 'translateY(' + y + 'px)';
  } else if (t === 'zoom_punch') {
    const s = interpolate(frame, [0, 7], [1.10, 1.0], { extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
    transform = 'scale(' + s + ')';
  }
  return <AbsoluteFill style={{ opacity: t === 'cut' ? 1 : fadeIn * fadeOut, transform }}>{children}</AbsoluteFill>;
};

const VisualBackdrop = ({ scene, durFrames, palette, isLandscape }) => {
  const frame = useCurrentFrame();
  const progress = Math.min(1, frame / Math.max(1, durFrames));
  const motion = scene.camera_motion || 'push_in';
  let scale = 1.06;
  let tx = 0;
  let ty = 0;
  if (motion === 'push_in') scale = interpolate(progress, [0, 1], [1.0, 1.14], { easing: Easing.inOut(Easing.sin) });
  else if (motion === 'pull_out') scale = interpolate(progress, [0, 1], [1.15, 1.02], { easing: Easing.inOut(Easing.sin) });
  else if (motion === 'pan_left') { scale = 1.14; tx = interpolate(progress, [0, 1], [38, -38], { easing: Easing.inOut(Easing.sin) }); }
  else if (motion === 'pan_right') { scale = 1.14; tx = interpolate(progress, [0, 1], [-38, 38], { easing: Easing.inOut(Easing.sin) }); }
  else if (motion === 'pan_up') { scale = 1.15; ty = interpolate(progress, [0, 1], [34, -34], { easing: Easing.inOut(Easing.sin) }); }
  else if (motion === 'snap_zoom') scale = interpolate(progress, [0, 0.14, 1], [1.0, 1.16, 1.20], { easing: Easing.out(Easing.cubic) });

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
            filter: 'contrast(1.08) saturate(0.92) brightness(0.84)',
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
            filter: 'contrast(1.08) saturate(1.02) brightness(0.90)',
          }}
        />
      ) : (
        <AbsoluteFill style={{ background: 'radial-gradient(circle at 50% 35%, #1A2234 0%, ' + palette.bg + ' 78%)' }} />
      )}
      <AbsoluteFill
        style={{
          background: isLandscape
            ? 'linear-gradient(180deg, rgba(6,8,14,0.45) 0%, rgba(6,8,14,0.12) 45%, rgba(6,8,14,0.82) 100%)'
            : 'linear-gradient(180deg, rgba(6,8,14,0.62) 0%, rgba(6,8,14,0.12) 44%, rgba(6,8,14,0.86) 100%)',
        }}
      />
      <DustMotes accent={palette.accent} isLandscape={isLandscape} />
    </AbsoluteFill>
  );
};

const ChapterCardScene = ({ scene, durFrames, palette, isLandscape }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame, fps, config: { damping: 14, stiffness: 120 } });
  const lineW = interpolate(pop, [0, 1], [0, isLandscape ? 320 : 180]);
  return (
    <AbsoluteFill>
      <VisualBackdrop scene={scene} durFrames={durFrames} palette={palette} isLandscape={isLandscape} />
      <AbsoluteFill style={{ backgroundColor: 'rgba(7,9,15,0.62)', justifyContent: 'center', alignItems: 'center', padding: isLandscape ? '80px 160px' : '160px 64px' }}>
        {scene.chapter_label && (
          <div
            style={{
              fontFamily: FONT_MONO,
              fontSize: isLandscape ? 26 : 24,
              fontWeight: 800,
              letterSpacing: '0.22em',
              color: palette.accent,
              textTransform: 'uppercase',
              marginBottom: 18,
              opacity: pop,
            }}
          >
            {scene.chapter_label}
          </div>
        )}
        <div style={{ width: lineW, height: 5, borderRadius: 99, backgroundColor: palette.accent, marginBottom: 28, boxShadow: '0 0 28px ' + palette.accent }} />
        <div
          style={{
            fontFamily: FONT_SERIF,
            fontSize: isLandscape ? 82 : 64,
            fontWeight: 900,
            color: '#F8FAFC',
            textAlign: 'center',
            lineHeight: 1.15,
            textShadow: '0 10px 36px rgba(0,0,0,0.9)',
            transform: 'scale(' + interpolate(pop, [0, 1], [0.92, 1]) + ')',
            opacity: pop,
          }}
        >
          {scene.on_screen_headline || scene.chapter_title || ''}
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

const StatCalloutScene = ({ scene, durFrames, palette, isLandscape }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame, fps, config: { damping: 13, stiffness: 130 } });
  const statVal = String(scene.stat_value || '').trim();
  const headline = String(scene.on_screen_headline || '').trim();
  return (
    <AbsoluteFill>
      <VisualBackdrop scene={scene} durFrames={durFrames} palette={palette} isLandscape={isLandscape} />
      <AbsoluteFill style={{ backgroundColor: 'rgba(7,9,15,0.52)', justifyContent: 'center', alignItems: 'center', padding: isLandscape ? '80px 140px 210px' : '180px 60px 440px' }}>
        <div
          style={{
            backgroundColor: 'rgba(13,18,30,0.82)',
            border: '2px solid ' + palette.accent,
            borderRadius: 28,
            padding: isLandscape ? '44px 72px' : '36px 44px',
            boxShadow: '0 28px 90px rgba(0,0,0,0.72)',
            transform: 'scale(' + interpolate(pop, [0, 1], [0.86, 1]) + ')',
            opacity: pop,
            textAlign: 'center',
            maxWidth: isLandscape ? 1280 : 940,
          }}
        >
          {statVal && (
            <div
              style={{
                fontFamily: FONT_MONO,
                fontSize: isLandscape ? 128 : 112,
                fontWeight: 900,
                color: palette.accent,
                lineHeight: 1.05,
                textShadow: '0 0 36px rgba(245,184,46,0.35)',
              }}
            >
              {statVal}
            </div>
          )}
          {headline && (
            <div
              style={{
                fontFamily: FONT_SANS,
                fontSize: isLandscape ? 44 : 42,
                fontWeight: 800,
                color: '#F8FAFC',
                marginTop: 16,
                lineHeight: 1.25,
              }}
            >
              {headline}
            </div>
          )}
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

const QuoteCardScene = ({ scene, durFrames, palette, isLandscape }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame, fps, config: { damping: 14, stiffness: 120 } });
  const quoteText = String(scene.on_screen_headline || scene.narration || '').slice(0, 150);
  const attrib = String(scene.stat_value || '').trim();
  return (
    <AbsoluteFill>
      <VisualBackdrop scene={scene} durFrames={durFrames} palette={palette} isLandscape={isLandscape} />
      <AbsoluteFill style={{ backgroundColor: 'rgba(7,9,15,0.65)', justifyContent: 'center', alignItems: 'center', padding: isLandscape ? '90px 180px 210px' : '180px 64px 440px' }}>
        <div
          style={{
            borderLeft: '6px solid ' + palette.accent,
            paddingLeft: 36,
            maxWidth: isLandscape ? 1320 : 900,
            transform: 'translateX(' + interpolate(pop, [0, 1], [-30, 0]) + 'px)',
            opacity: pop,
          }}
        >
          <div style={{ fontFamily: FONT_SERIF, fontStyle: 'italic', fontSize: isLandscape ? 54 : 46, fontWeight: 700, color: '#F8FAFC', lineHeight: 1.32, textShadow: '0 6px 24px rgba(0,0,0,0.85)' }}>
            "{quoteText}"
          </div>
          {attrib && (
            <div style={{ fontFamily: FONT_MONO, fontSize: isLandscape ? 26 : 24, color: palette.accent, marginTop: 22, letterSpacing: '0.06em' }}>
              — {attrib}
            </div>
          )}
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

const CinematicScene = ({ scene, durFrames, palette, isLandscape }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame, fps, config: { damping: 15, stiffness: 140 } });
  const head = String(scene.on_screen_headline || '').trim();
  const yearTag = String(scene.stat_value || '').trim();

  return (
    <AbsoluteFill>
      <VisualBackdrop scene={scene} durFrames={durFrames} palette={palette} isLandscape={isLandscape} />
      {isLandscape ? (
        (head || yearTag) ? (
          <div
            style={{
              position: 'absolute',
              top: 64,
              left: 84,
              maxWidth: 920,
              opacity: pop,
              transform: 'translateY(' + interpolate(pop, [0, 1], [-18, 0]) + 'px)',
              zIndex: 15,
            }}
          >
            {yearTag && (
              <div style={{ display: 'inline-block', backgroundColor: palette.accent, color: '#07090F', fontFamily: FONT_MONO, fontSize: 22, fontWeight: 900, padding: '6px 18px', borderRadius: 8, marginBottom: 12, letterSpacing: '0.08em' }}>
                {yearTag}
              </div>
            )}
            {head && (
              <div style={{ fontFamily: FONT_SANS, fontSize: 44, fontWeight: 900, color: '#F8FAFC', textShadow: '0 6px 24px rgba(0,0,0,0.92)', lineHeight: 1.18 }}>
                {head}
              </div>
            )}
          </div>
        ) : null
      ) : (
        head ? (
          <div
            style={{
              position: 'absolute',
              top: 168,
              left: 56,
              right: 56,
              textAlign: 'center',
              opacity: pop,
              transform: 'scale(' + interpolate(pop, [0, 1], [0.92, 1]) + ')',
              zIndex: 15,
            }}
          >
            {yearTag && (
              <div style={{ display: 'inline-block', backgroundColor: palette.accent, color: '#07090F', fontFamily: FONT_MONO, fontSize: 24, fontWeight: 900, padding: '6px 20px', borderRadius: 99, marginBottom: 16 }}>
                {yearTag}
              </div>
            )}
            <div style={{ display: 'inline-block', backgroundColor: 'rgba(7,9,15,0.58)', border: '1px solid rgba(255,255,255,0.14)', borderRadius: 18, padding: '10px 26px', fontFamily: FONT_SANS, fontSize: 54, fontWeight: 900, color: '#F8FAFC', textShadow: '0 4px 20px rgba(0,0,0,0.95)', lineHeight: 1.14 }}>
              {head}
            </div>
          </div>
        ) : null
      )}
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
  const { width, height } = useVideoConfig();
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

  const renderScene = (sc, dur) => {
    const comp = sc.visual_component || 'cinematic';
    if (comp === 'chapter_card') return <ChapterCardScene scene={sc} durFrames={dur} palette={palette} isLandscape={isLandscape} />;
    if (comp === 'stat_callout') return <StatCalloutScene scene={sc} durFrames={dur} palette={palette} isLandscape={isLandscape} />;
    if (comp === 'quote_card') return <QuoteCardScene scene={sc} durFrames={dur} palette={palette} isLandscape={isLandscape} />;
    return <CinematicScene scene={sc} durFrames={dur} palette={palette} isLandscape={isLandscape} />;
  };

  return (
    <AbsoluteFill style={{ backgroundColor: palette.bg }}>
      {scenes.map((sc, idx) => {
        const dur = Math.max(15, sc.endFrame - sc.startFrame);
        return (
          <Sequence key={idx} from={sc.startFrame} durationInFrames={dur}>
            <SceneTransition durFrames={dur} transition={sc.transition}>
              {renderScene(sc, dur)}
            </SceneTransition>
          </Sequence>
        );
      })}
      <AbsoluteFill style={{ pointerEvents: 'none', boxShadow: isLandscape ? 'inset 0 0 220px rgba(0,0,0,0.68)' : 'inset 0 0 180px rgba(0,0,0,0.68)' }} />
      {!isLandscape && frame < 11 && (
        <AbsoluteFill style={{ pointerEvents: 'none', backgroundColor: palette.accent, opacity: interpolate(frame, [0, 11], [0.22, 0], { extrapolateRight: 'clamp' }) }} />
      )}
      {!isLandscape && scenes.length >= 3 && (
        <div style={{ position: 'absolute', top: 74, left: 56, right: 56, display: 'flex', gap: 8, zIndex: 40 }}>
          {scenes.map((_, i) => (
            <div key={i} style={{ flex: 1, height: 6, borderRadius: 99, backgroundColor: i <= activeIdx ? palette.accent : 'rgba(255,255,255,0.18)' }} />
          ))}
        </div>
      )}
      {isLandscape && (
        <div style={{ position: 'absolute', top: 38, right: 64, fontFamily: FONT_MONO, fontSize: 18, fontWeight: 700, color: 'rgba(248,250,252,0.42)', letterSpacing: '0.14em', zIndex: 40 }}>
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