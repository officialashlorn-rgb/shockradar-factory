import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { bundle } from '@remotion/bundler';
import { renderMedia, selectComposition } from '@remotion/renderer';

const rootDir = process.cwd();
const props = JSON.parse(fs.readFileSync(path.join(rootDir, 'engine/public/props.json'), 'utf-8'));
const audioPlan = JSON.parse(fs.readFileSync(path.join(rootDir, 'audio_plan.json'), 'utf-8'));

console.log('Bundling Beyond Known YouTube Studio Engine...');
const serveUrl = await bundle({
  entryPoint: path.join(rootDir, 'engine/src/index.jsx'),
  publicDir: path.join(rootDir, 'engine/public'),
});

const composition = await selectComposition({
  serveUrl,
  id: 'MainVideo',
  inputProps: props,
});

const cpuCount = Math.max(2, Math.min(4, os.cpus()?.length || 2));
console.log('Rendering frames:', composition.durationInFrames, composition.width + 'x' + composition.height, 'Format:', props.format, 'Shots:', (props.scenes || []).length, 'Concurrency:', cpuCount);
let lastLoggedBucket = -1;
await renderMedia({
  composition,
  serveUrl,
  codec: 'h264',
  crf: audioPlan.is_long ? 23 : 21,
  pixelFormat: 'yuv420p',
  outputLocation: path.join(rootDir, 'raw_remotion.mp4'),
  inputProps: props,
  concurrency: cpuCount,
  onProgress: ({ progress }) => {
    const bucket = Math.floor(progress * 10);
    if (bucket > lastLoggedBucket) {
      lastLoggedBucket = bucket;
      console.log(`Remotion render progress: ${bucket * 10}%`);
    }
  },
});

console.log('Mixing voice + punchy ducked dark music + SFX...');
const totalSec = Number(audioPlan.total_sec) || composition.durationInFrames / 30;
const fadeOut = Math.max(0.8, totalSec - 1.5);
const args = ['-y', '-i', 'raw_remotion.mp4', '-i', 'voice_master.wav'];
const chains = [];
const mixIns = [];
let inIdx = 2;

if (audioPlan.music_path && fs.existsSync(audioPlan.music_path)) {
  args.push('-stream_loop', '-1', '-i', audioPlan.music_path);
  chains.push('[1:a]volume=1.22,apad,asplit=2[v_main][v_sc]');
  const musicVol = audioPlan.is_long ? '0.18' : '0.28';
  const fadeInFilter = audioPlan.is_long ? 'afade=t=in:st=0:d=0.6,' : '';
  chains.push(`[${inIdx}:a]aresample=44100,aformat=channel_layouts=stereo,volume=${musicVol},${fadeInFilter}afade=t=out:st=${fadeOut.toFixed(2)}:d=1.4[m_raw]`);
  chains.push('[m_raw][v_sc]sidechaincompress=threshold=0.02:ratio=6:attack=18:release=300:makeup=1[m_duck]');
  mixIns.push('[v_main]', '[m_duck]');
  inIdx++;
} else {
  chains.push('[1:a]volume=1.22,apad[v_main]');
  mixIns.push('[v_main]');
}

const sfxList = (audioPlan.sfx_events || []).slice(0, 36);
for (let i = 0; i < sfxList.length; i++) {
  const ev = sfxList[i];
  if (!ev.path || !fs.existsSync(ev.path)) continue;
  args.push('-i', ev.path);
  const ms = Math.max(0, Number(ev.ms) || 0);
  chains.push(`[${inIdx}:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.28,adelay=${ms}|${ms}[sfx${i}]`);
  mixIns.push(`[sfx${i}]`);
  inIdx++;
}

chains.push(`${mixIns.join('')}amix=inputs=${mixIns.length}:duration=longest:normalize=0,alimiter=limit=0.95[aout]`);
args.push(
  '-filter_complex', chains.join(';'),
  '-map', '0:v',
  '-map', '[aout]',
  '-t', totalSec.toFixed(2),
  '-c:v', 'copy',
  '-c:a', 'aac',
  '-b:a', '160k',
  '-movflags', '+faststart',
  'output.mp4'
);
execFileSync('ffmpeg', args, { stdio: 'inherit' });
console.log('Final output.mp4 ready!');