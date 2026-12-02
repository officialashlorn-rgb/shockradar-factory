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

    bd = subprocess.run(['ffmpeg', '-i', video_path, '-vf', 'blackdetect=d=0.8:pix_th=0.10', '-an', '-f', 'null', '-'], capture_output=True, text=True)
    bhits = re.findall(r'black_duration:([0-9.]+)', bd.stderr or '')
    info['black_segments'] = len(bhits)

    return {'pass': len(issues) == 0, 'issues': issues, 'info': info}

rep = run_qc('output.mp4')
json.dump(rep, open('qc_report.json', 'w', encoding='utf-8'))
print('Technical QC:', rep)
if not rep['pass']:
    raise RuntimeError('TECH_QC_FAILED: ' + '; '.join(rep['issues']))