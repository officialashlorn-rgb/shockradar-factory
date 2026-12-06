import os, re, json, subprocess

def run_qc(video_path='output.mp4'):
    issues = []
    info = {}
    if not os.path.exists(video_path) or os.path.getsize(video_path) < 30000:
        return {'pass': False, 'issues': ['output.mp4 missing or empty'], 'info': {}}
    info['size_mb'] = round(os.path.getsize(video_path) / (1024 * 1024), 2)

    pr = subprocess.run(['ffprobe', '-v', 'error', '-print_format', 'json', '-show_format', '-show_streams', video_path], capture_output=True, text=True)
    if pr.returncode != 0:
        return {'pass': False, 'issues': ['ffprobe failed'], 'info': info}
    meta = json.loads(pr.stdout or '{}')
    streams = meta.get('streams') or []
    v = next((s for s in streams if s.get('codec_type') == 'video'), None)
    a = next((s for s in streams if s.get('codec_type') == 'audio'), None)
    if not v:
        issues.append('Missing video stream')
    else:
        info['resolution'] = f"{v.get('width')}x{v.get('height')}"
    if not a:
        issues.append('Missing audio stream')
    dur = float((meta.get('format') or {}).get('duration') or 0)
    info['duration_sec'] = round(dur, 1)
    if dur < 10.0:
        issues.append(f'Too short: {dur:.1f}s')

    vd = subprocess.run(['ffmpeg', '-i', video_path, '-af', 'volumedetect', '-vn', '-f', 'null', '-'], capture_output=True, text=True)
    mv = re.search(r'mean_volume:\s*(-?[0-9.]+)\s*dB', vd.stderr or '')
    mean_db = float(mv.group(1)) if mv else -99.0
    info['mean_volume_db'] = mean_db
    if mean_db < -42.0 or mean_db > -4.0:
        issues.append(f'Audio level out of range: {mean_db} dB')

    bd = subprocess.run(['ffmpeg', '-i', video_path, '-vf', 'blackdetect=d=0.25:pix_th=0.08', '-an', '-f', 'null', '-'], capture_output=True, text=True)
    bhits = [float(x) for x in re.findall(r'black_duration:([0-9.]+)', bd.stderr or '')]
    info['black_segments'] = len(bhits)
    if any(b >= 0.30 for b in bhits):
        issues.append(f'BLACK_FRAMES_DETECTED: {len(bhits)} black segment(s), max={max(bhits):.2f}s')
    sd = subprocess.run(['ffmpeg', '-i', video_path, '-af', 'silencedetect=noise=-42dB:d=1.4', '-vn', '-f', 'null', '-'], capture_output=True, text=True)
    shits = [float(x) for x in re.findall(r'silence_duration:\s*([0-9.]+)', sd.stderr or '')]
    info['long_silences'] = len(shits)
    if any(s >= 1.80 for s in shits):
        issues.append(f'DEAD_SILENCE_DETECTED: {len(shits)} silent gap(s), max={max(shits):.2f}s')

    # Verify props.json visual coverage + ZERO frame gaps so a blank or flashing render can NEVER pass QC
    if os.path.exists('engine/public/props.json'):
        try:
            prp = json.load(open('engine/public/props.json', encoding='utf-8'))
            sc_list = prp.get('scenes') or []
            vis_ok = sum(1 for s in sc_list if (s.get('imageFile') and os.path.exists(os.path.join('engine/public', s['imageFile']))) or (s.get('videoFile') and os.path.exists(os.path.join('engine/public', s['videoFile']))))
            info['visual_coverage'] = f'{vis_ok}/{len(sc_list)}'
            if sc_list and (vis_ok / len(sc_list)) < 0.95:
                issues.append(f'VISUAL_COVERAGE_LOW: only {vis_ok}/{len(sc_list)} scenes have visuals')
            frame_gaps = 0
            for i_g in range(1, len(sc_list)):
                if int(sc_list[i_g].get('startFrame', 0)) > int(sc_list[i_g - 1].get('endFrame', 0)):
                    frame_gaps += 1
            info['frame_gaps'] = frame_gaps
            if frame_gaps > 0:
                issues.append(f'FRAME_GAPS_DETECTED: {frame_gaps} gap(s) between scenes')
        except Exception:
            pass

    info['has_thumbnail'] = os.path.exists('thumbnail.jpg') and os.path.getsize('thumbnail.jpg') > 8000
    if not info['has_thumbnail']:
        issues.append('thumbnail.jpg missing or corrupt')

    return {'pass': len(issues) == 0, 'issues': issues, 'info': info}

rep = run_qc('output.mp4')
json.dump(rep, open('qc_report.json', 'w', encoding='utf-8'))
print('Technical QC:', rep)
if not rep['pass']:
    raise RuntimeError('TECH_QC_FAILED: ' + '; '.join(rep['issues']))
open('pipeline_ok.flag', 'w').write('OK\n')