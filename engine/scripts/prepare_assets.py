import os, io, re, json, glob, math, time, base64, random, asyncio, subprocess, requests
import edge_tts
from PIL import Image, ImageOps, ImageStat, ImageDraw, ImageFont

payload = json.loads(base64.b64decode(os.environ['PAYLOAD_B64']).decode('utf-8'))
bp = json.load(open('expanded_blueprint.json', encoding='utf-8')) if os.path.exists('expanded_blueprint.json') else (payload.get('blueprint') or {})
fmt = payload.get('format', 'short')
is_long = (fmt == 'long')
W, H = (1920, 1080) if is_long else (1080, 1920)
FPS = 30
brand_voice = payload.get('voice_name') or 'en-US-AndrewMultilingualNeural'
gen_scene_url = payload.get('gen_scene_url', '')
qc_scene_url = payload.get('qc_scene_url', '')
cb_token = payload.get('cb_token', '')
pexels_key = (os.environ.get('PEXELS_API_KEY') or '').strip()
pixabay_key = (os.environ.get('PIXABAY_API_KEY') or '').strip()
job_id = os.environ['JOB_ID']
scenes = bp.get('scenes') or []
palette = payload.get('palette') or {'bg': '#07090F', 'accent': '#F5B82E'}

os.makedirs('assets/sfx', exist_ok=True)
os.makedirs('engine/public/scenes', exist_ok=True)
os.makedirs('engine/public/clips', exist_ok=True)

UA = {'User-Agent': 'BeyondKnownStudio/1.2 (https://youtube.com/@beyondknown_fact; contact@beyondknown.media)'}

SPACE_ALLOW_WORDS = {
    'space', 'planet', 'earth', 'moon', 'sun', 'solar', 'star', 'stars', 'galaxy', 'nebula', 'asteroid',
    'meteor', 'comet', 'orbit', 'cosmos', 'universe', 'mars', 'jupiter', 'saturn', 'venus', 'mercury',
    'black hole', 'supernova', 'eclipse', 'atmosphere', 'astronaut', 'rocket', 'satellite', 'telescope',
    'voyager', 'apollo', 'spacecraft', 'lunar', 'gravity', 'supercontinent', 'impact', 'ice age', 'snowball earth'
}
SPACE_BLOCK_WORDS = {
    'dinosaur', 'dinosaurs', 't-rex', 'tyrannosaurus', 'velociraptor', 'viking', 'vikings', 'roman', 'rome',
    'assassin', 'assassins', 'alamut', 'persian', 'achaemenid', 'medieval', 'castle', 'knight', 'pharaoh',
    'pyramid', 'samurai', 'spartan', 'gladiator', 'emperor', 'king', 'queen', 'sword', 'battle', 'soldier'
}

def is_nasa_domain_safe(narration, query):
    low = f"{narration} {query}".lower()
    if any(b in low for b in SPACE_BLOCK_WORDS):
        return False
    return any(a in low for a in SPACE_ALLOW_WORDS)

def probe_dur(path, fallback=3.0):
    if not os.path.exists(path) or os.path.getsize(path) < 500:
        return fallback
    p = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', path], capture_output=True, text=True)
    try:
        return max(0.25, float(p.stdout.strip() or fallback))
    except Exception:
        return fallback

def tts_pronounce_clean(text):
    t = ' '.join(str(text or '').replace('\r', ' ').split())
    t = re.sub(r'\bBCE\b', 'B C E', t)
    t = re.sub(r'\bBC\b', 'B C', t)
    t = re.sub(r'\bAD\b', 'A D', t)
    t = re.sub(r'\$(\d+(?:\.\d+)?)M\b', r'\1 million dollars', t)
    t = re.sub(r'\$(\d+(?:\.\d+)?)B\b', r'\1 billion dollars', t)
    return t

async def synth_scene_tts(txt, out_mp3, vname, rate_str):
    try:
        comm = edge_tts.Communicate(txt, vname, rate=rate_str, boundary='WordBoundary')
    except TypeError:
        comm = edge_tts.Communicate(txt, vname, rate=rate_str)
    wlist = []
    with open(out_mp3, 'wb') as out_f:
        async for chunk in comm.stream():
            ct = chunk.get('type')
            if ct == 'audio':
                out_f.write(chunk['data'])
            elif ct == 'WordBoundary':
                s = chunk['offset'] / 10_000_000.0
                d = chunk['duration'] / 10_000_000.0
                w = str(chunk.get('text', '')).strip()
                if w:
                    wlist.append((s, s + max(d, 0.08), w))
    return wlist

# 1. Single Consistent Natural Narrator
rate_str = '+0%' if is_long else '+4%'
concat_list = []
all_words = []
scene_timings = []
chapters_real = []
seen_acts = set()
cursor_sec = 0.0
used_voice = brand_voice

for idx, sc in enumerate(scenes):
    raw_nar = ' '.join(str(sc.get('narration', '')).replace('\r', ' ').split()) or 'Watch closely.'
    spoken_nar = tts_pronounce_clean(raw_nar)
    raw_mp3 = f'tts_{idx}.mp3'
    wav_out = f'tts_{idx}.wav'
    w_rel = []
    tts_ok = False
    for cand in [brand_voice, 'en-US-AndrewMultilingualNeural', 'en-US-AndrewNeural']:
        try:
            w_rel = asyncio.run(synth_scene_tts(spoken_nar, raw_mp3, cand, rate_str))
            if os.path.exists(raw_mp3) and os.path.getsize(raw_mp3) > 800:
                tts_ok = True
                used_voice = cand
                break
        except Exception as e:
            print('TTS retry:', cand, e, flush=True)

    target_d = 4.0 if is_long else 2.8
    if tts_ok:
        if idx == 0:
            tr = subprocess.run(['ffmpeg', '-y', '-i', raw_mp3, '-af', 'silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.04', '-ar', '44100', '-ac', '2', wav_out], capture_output=True)
            if tr.returncode != 0 or probe_dur(wav_out, 0.0) < 0.35:
                subprocess.run(['ffmpeg', '-y', '-i', raw_mp3, '-ar', '44100', '-ac', '2', wav_out], check=True)
        else:
            subprocess.run(['ffmpeg', '-y', '-i', raw_mp3, '-ar', '44100', '-ac', '2', wav_out], check=True)
    else:
        subprocess.run(['ffmpeg', '-y', '-f', 'lavfi', '-t', f'{target_d:.2f}', '-i', 'anullsrc=r=44100:cl=stereo', wav_out], check=True)

    seg_dur = probe_dur(wav_out, target_d)
    default_pause = 260 if is_long else 110
    pause_sec = min(0.55, max(0.0, float(sc.get('pause_after_ms') or default_pause) / 1000.0))
    if not is_long and idx == len(scenes) - 1:
        pause_sec = 0.0

    concat_list.append(wav_out)
    if pause_sec > 0.05:
        sil_wav = f'sil_{idx}.wav'
        subprocess.run(['ffmpeg', '-y', '-f', 'lavfi', '-t', f'{pause_sec:.3f}', '-i', 'anullsrc=r=44100:cl=stereo', sil_wav], check=True)
        concat_list.append(sil_wav)

    if not w_rel:
        toks = [w for w in raw_nar.split() if w]
        weights = [max(2.0, float(len(re.sub(r'[^a-zA-Z0-9]', '', w)))) for w in toks]
        tot_w = max(1.0, sum(weights))
        acc_t = 0.0
        for w, wt in zip(toks, weights):
            dw = seg_dur * (wt / tot_w)
            w_rel.append((acc_t, acc_t + dw, w))
            acc_t += dw

    shift0 = max(0.0, (w_rel[0][0] - 0.04)) if (idx == 0 and w_rel and w_rel[0][0] > 0.08) else 0.0
    for (ws, we, wt) in w_rel:
        adj_s = max(0.0, ws - shift0)
        adj_e = max(adj_s + 0.08, we - shift0)
        all_words.append({'start': cursor_sec + adj_s, 'end': cursor_sec + adj_e, 'text': wt.strip(), 'sceneIdx': idx})

    act_idx = sc.get('act_index')
    if is_long and act_idx and act_idx not in seen_acts:
        seen_acts.add(act_idx)
        mm = int(cursor_sec // 60)
        ss = int(cursor_sec % 60)
        ch_title = str(sc.get('act_name') or sc.get('chapter_title') or sc.get('on_screen_headline') or f'Part {act_idx}').strip()
        chapters_real.append({'ts': f'{mm:02d}:{ss:02d}', 'title': ch_title[:48]})

    st_f = int(round(cursor_sec * FPS))
    en_f = int(round((cursor_sec + seg_dur + pause_sec) * FPS))
    scene_timings.append((st_f, max(st_f + 24, en_f), cursor_sec, seg_dur + pause_sec))
    cursor_sec += (seg_dur + pause_sec)

with open('voice_concat.txt', 'w') as cf:
    for p in concat_list:
        cf.write(f"file '{os.path.abspath(p)}'\n")
subprocess.run(['ffmpeg', '-y', '-f', 'concat', '-safe', '0', '-i', 'voice_concat.txt', '-af', 'highpass=f=75,acompressor=threshold=-18dB:ratio=2.8:attack=5:release=60,loudnorm=I=-14:TP=-1.5:LRA=8', '-ar', '44100', '-ac', '2', 'voice_master.wav'], check=True)
total_sec = max(cursor_sec + (0.40 if is_long else 0.12), probe_dur('voice_master.wav', cursor_sec) + (0.30 if is_long else 0.08))
total_frames = int(math.ceil(total_sec * FPS))

# 2. SFX + Music Bed (Checks music/ AND assets/music/ + Comma-Free Fallback!)
def valid_audio(path, min_dur=0.12):
    return os.path.exists(path) and os.path.getsize(path) > 2000 and probe_dur(path, 0.0) >= min_dur

def synth_sfx(cue, out_mp3):
    c = cue.lower()
    if any(k in c for k in ('boom', 'impact', 'drop', 'hit', 'thunder', 'slam')):
        subprocess.run(['ffmpeg', '-y', '-f', 'lavfi', '-i', 'aevalsrc=0.72*sin(2*PI*(86*exp(-5*t)+32)*t)*exp(-3.4*t):s=44100:d=0.85', '-af', 'lowpass=f=260,afade=t=out:st=0.45:d=0.40', '-b:a', '128k', out_mp3], check=True)
    elif any(k in c for k in ('click', 'pop', 'ping', 'radar', 'tick', 'clock')):
        subprocess.run(['ffmpeg', '-y', '-f', 'lavfi', '-i', 'aevalsrc=0.38*sin(2*PI*1280*t)*exp(-14*t)+0.22*sin(2*PI*1920*t)*exp(-16*t):s=44100:d=0.32', '-b:a', '128k', out_mp3], check=True)
    else:
        subprocess.run(['ffmpeg', '-y', '-f', 'lavfi', '-t', '0.36', '-i', 'anoisesrc=c=pink:r=44100:a=0.28', '-af', 'bandpass=f=600:w=420,afade=t=in:st=0:d=0.12,afade=t=out:st=0.16:d=0.20', '-b:a', '128k', out_mp3], check=True)

sfx_events = []
SFX_STOP = {'a','an','the','sound','effect','effects','sfx','audio','sudden','final','subtle','soft','loud'}
for idx, sc in enumerate(scenes):
    raw_cue = str(sc.get('sfx_cue') or 'whoosh').strip()
    if 'silence' in raw_cue.lower() or 'none' in raw_cue.lower():
        continue
    toks = [t for t in re.findall(r'[a-z0-9]+', raw_cue.lower()) if t not in SFX_STOP]
    slug = '_'.join(toks[:2])[:28] or 'whoosh'
    sfx_path = f'assets/sfx/{slug}.mp3'
    if not valid_audio(sfx_path):
        synth_sfx(' '.join(toks[:2]) or 'whoosh', sfx_path)
    sfx_events.append({'ms': int(round(scene_timings[idx][2] * 1000)), 'path': os.path.abspath(sfx_path)})

music_globs = (
    (glob.glob('music/long/*.mp3') if is_long else glob.glob('music/short/*.mp3'))
    + glob.glob('music/*.mp3')
    + glob.glob('assets/music/*.mp3')
)
m_files = [m for m in music_globs if valid_audio(m, 8.0)]
music_path = ''
if m_files:
    music_path = os.path.abspath(random.choice(m_files))
    print('Using repository music track:', os.path.basename(music_path), flush=True)
else:
    try:
        subprocess.run([
            'ffmpeg', '-y', '-f', 'lavfi',
            '-i', 'aevalsrc=0.065*sin(2*PI*55.0*t)*(0.65+0.35*sin(2*PI*0.85*t))+0.036*sin(2*PI*82.4*t)*(0.55+0.45*sin(2*PI*0.28*t))+0.018*sin(2*PI*110.0*t)*(0.5+0.5*sin(2*PI*0.4*t)):s=44100:d=45',
            '-af', 'lowpass=f=215', '-ar', '44100', '-ac', '2',
            'dark_cinema_bed.wav'
        ], check=True)
        music_path = os.path.abspath('dark_cinema_bed.wav')
    except Exception as me:
        print('Synth music bed skipped:', me, flush=True)

# 3. AI-VERIFIED MULTI-SOURCE MEDIA ENGINE (NASA + Wikimedia Commons + Pixabay/Pexels + Flux AI Fallback)
source_stats = {}
used_media_ids = set()
gate2_scores = []
gate2_retries = 0
remotion_scenes = []

def image_has_detail(im):
    try:
        st = ImageStat.Stat(im.convert('RGB'))
        return (sum(st.stddev) / 3.0) >= 18.0
    except Exception:
        return True

def verify_external_media_with_ai(pil_img, sc, provider_name, source_title):
    """Strict AI Vision Relevance Gate: Rejects mismatched footage (e.g. stars for dinosaurs!) immediately."""
    if not qc_scene_url:
        return False, 0.0
    try:
        time.sleep(1.0)
        thumb = pil_img.copy()
        thumb.thumbnail((512, 512))
        tb = io.BytesIO()
        thumb.save(tb, 'JPEG', quality=78)
        r = requests.post(
            qc_scene_url,
            headers={'x-cb-token': cb_token},
            json={
                'job_id': job_id,
                'mode': 'external_relevance',
                'media_provider': provider_name,
                'source_title': source_title,
                'image_b64': base64.b64encode(tb.getvalue()).decode(),
                'mime': 'image/jpeg',
                'narration': sc.get('narration', ''),
                'visual_spec': sc.get('visual_spec', ''),
            },
            timeout=35,
        )
        if r.ok:
            qc = r.json()
            sc_val = float(qc.get('score', 5.0))
            ok = bool(qc.get('pass', False)) and sc_val >= 7.8
            print(f'  AI Relevance [{provider_name}] "{source_title[:42]}" -> pass={ok} score={sc_val} ({qc.get("flaws", [])[:1]})', flush=True)
            return ok, sc_val
    except Exception as e:
        print(f'  AI Relevance warn [{provider_name}]:', e, flush=True)
    return False, 0.0

def transcode_and_verify_video(idx, raw_mp4, need_dur, sc, provider_name, source_title):
    out_rel = f'clips/clip_{idx}.mp4'
    out_abs = os.path.join('engine/public', out_rel)
    dur_src = probe_dur(raw_mp4, 6.0)
    mid_ts = min(max(0.5, dur_src * 0.35), max(0.5, dur_src - 0.5))
    frame_jpg = f'chk_vid_{idx}.jpg'
    subprocess.run(['ffmpeg', '-y', '-ss', f'{mid_ts:.2f}', '-i', raw_mp4, '-vframes', '1', '-q:v', '4', frame_jpg], capture_output=True)
    if not (os.path.exists(frame_jpg) and os.path.getsize(frame_jpg) > 3000):
        return ''
    im_chk = Image.open(frame_jpg).convert('RGB')
    if not image_has_detail(im_chk):
        return ''
    ok, sc_val = verify_external_media_with_ai(im_chk, sc, provider_name, source_title)
    if not ok:
        return ''
    clip_dur = max(2.0, min(need_dur + 0.6, 22.0))
    vf = f'scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},format=yuv420p'
    subprocess.run([
        'ffmpeg', '-y', '-stream_loop', '-1', '-i', raw_mp4,
        '-t', f'{clip_dur:.2f}', '-an', '-vf', vf,
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23',
        '-movflags', '+faststart', out_abs
    ], check=True)
    if os.path.exists(out_abs) and os.path.getsize(out_abs) > 25000:
        source_stats[provider_name] = source_stats.get(provider_name, 0) + 1
        gate2_scores.append(sc_val)
        return out_rel
    return ''

def fetch_nasa_video(idx, query, need_dur, sc):
    """100% FREE Keyless NASA Video API — Strictly domain-checked & AI Vision verified!"""
    if not is_nasa_domain_safe(sc.get('narration', ''), query):
        print(f'Scene {idx+1}: NASA blocked by domain safety guard (not a space/cosmos scene).', flush=True)
        return ''
    clean_q = ' '.join(re.findall(r'[a-zA-Z0-9]+', str(query or ''))[:4]) or 'earth from space'
    try:
        r = requests.get('https://images-api.nasa.gov/search', params={'q': clean_q, 'media_type': 'video', 'page_size': 6}, headers=UA, timeout=15)
        if not r.ok:
            return ''
        items = ((r.json().get('collection') or {}).get('items') or [])[:4]
        for it in items:
            d0 = (it.get('data') or [{}])[0]
            nid = f"nasa_{d0.get('nasa_id', '')}"
            title = str(d0.get('title') or clean_q)
            if not nid or nid in used_media_ids:
                continue
            href = it.get('href')
            if not href:
                continue
            ar = requests.get(href, headers=UA, timeout=12)
            if not ar.ok:
                continue
            assets = [u for u in ar.json() if isinstance(u, str) and u.lower().endswith('.mp4')]
            # Prefer ~medium or ~mobile mp4 so download is fast and clean
            mp4_url = next((u for u in assets if '~medium.mp4' in u), next((u for u in assets if '~small.mp4' in u or '~mobile.mp4' in u), assets[0] if assets else ''))
            if not mp4_url:
                continue
            vr = requests.get(mp4_url, headers=UA, timeout=30)
            if not (vr.ok and 60000 < len(vr.content) < 35_000_000):
                continue
            raw_mp4 = f'nasa_{idx}.mp4'
            open(raw_mp4, 'wb').write(vr.content)
            rel = transcode_and_verify_video(idx, raw_mp4, need_dur, sc, 'NASA-VID', title)
            if rel:
                used_media_ids.add(nid)
                return rel
    except Exception as e:
        print(f'Scene {idx+1} NASA warn:', e, flush=True)
    return ''

def fetch_wikimedia_image(idx, query, sc):
    """100% FREE Keyless Wikimedia Commons Real Historical Photos/Ruins/Fossils — AI Vision verified!"""
    clean_q = ' '.join(re.findall(r'[a-zA-Z0-9]+', str(query or ''))[:4])
    if not clean_q:
        return ''
    out_rel = f'scenes/scene_{idx}.jpg'
    out_abs = os.path.join('engine/public', out_rel)
    try:
        r = requests.get(
            'https://commons.wikimedia.org/w/api.php',
            params={'action': 'query', 'list': 'search', 'srnamespace': 6, 'srsearch': f'{clean_q} filetype:bitmap', 'srlimit': 6, 'format': 'json'},
            headers=UA,
            timeout=12,
        )
        if not r.ok:
            return ''
        hits = ((r.json().get('query') or {}).get('search') or [])[:4]
        for h in hits:
            ftitle = str(h.get('title') or '')
            if not ftitle or ftitle in used_media_ids or ftitle.lower().endswith(('.svg', '.gif', '.pdf', '.tif')):
                continue
            ir = requests.get(
                'https://commons.wikimedia.org/w/api.php',
                params={'action': 'query', 'titles': ftitle, 'prop': 'imageinfo', 'iiprop': 'url|size|mime', 'iiurlwidth': 1600, 'format': 'json'},
                headers=UA,
                timeout=12,
            )
            if not ir.ok:
                continue
            for pg in ((ir.json().get('query') or {}).get('pages') or {}).values():
                ii = (pg.get('imageinfo') or [{}])[0]
                u = ii.get('thumburl') or ii.get('url') or ''
                mime = str(ii.get('mime') or '')
                if not u or not mime.startswith('image/'):
                    continue
                img_r = requests.get(u, headers=UA, timeout=20)
                if not (img_r.ok and len(img_r.content) > 15000):
                    continue
                im = Image.open(io.BytesIO(img_r.content)).convert('RGB')
                if min(im.size) < 420 or not image_has_detail(im):
                    continue
                ok, sc_val = verify_external_media_with_ai(im, sc, 'WIKIMEDIA-IMG', ftitle.replace('File:', ''))
                if ok:
                    im_fit = ImageOps.fit(im, (W, H), method=Image.Resampling.LANCZOS)
                    im_fit.save(out_abs, 'JPEG', quality=92)
                    used_media_ids.add(ftitle)
                    source_stats['WIKIMEDIA'] = source_stats.get('WIKIMEDIA', 0) + 1
                    gate2_scores.append(sc_val)
                    return out_rel
    except Exception as e:
        print(f'Scene {idx+1} Wikimedia warn:', e, flush=True)
    return ''

def fetch_stock_video_clip(idx, query, need_dur, sc):
    """Optional Pixabay/Pexels Stock Video — AI Vision verified before use!"""
    orient = 'landscape' if is_long else 'portrait'
    clean_q = ' '.join(re.findall(r'[a-zA-Z0-9]+', str(query or ''))[:3]) or 'dark night sky'

    candidates = []
    if pexels_key:
        try:
            r = requests.get('https://api.pexels.com/videos/search', params={'query': clean_q, 'orientation': orient, 'per_page': 6, 'size': 'medium'}, headers={'Authorization': pexels_key}, timeout=15)
            if r.ok:
                for v in (r.json().get('videos') or []):
                    vid = f'px_{v.get("id")}'
                    if vid in used_media_ids or not (3 <= float(v.get('duration') or 0) <= 45):
                        continue
                    files = sorted([f for f in (v.get('video_files') or []) if f.get('file_type') == 'video/mp4' and int(f.get('width') or 0) >= (960 if is_long else 540)], key=lambda x: abs(int(x.get('width') or 0) - (1280 if is_long else 720)))
                    if files:
                        candidates.append((vid, files[0]['link'], 'PEXELS-VID', clean_q))
        except Exception as e:
            print(f'Scene {idx+1} Pexels warn:', e, flush=True)

    if not candidates and pixabay_key:
        try:
            r = requests.get('https://pixabay.com/api/videos/', params={'key': pixabay_key, 'q': clean_q, 'per_page': 6}, timeout=15)
            if r.ok:
                for h in (r.json().get('hits') or []):
                    vid = f'pb_{h.get("id")}'
                    if vid in used_media_ids:
                        continue
                    vids = h.get('videos') or {}
                    cand = vids.get('medium') or vids.get('large') or vids.get('small') or {}
                    if cand.get('url'):
                        candidates.append((vid, cand['url'], 'PIXABAY-VID', str(h.get('tags') or clean_q)))
        except Exception as e:
            print(f'Scene {idx+1} Pixabay warn:', e, flush=True)

    for (vid, dl_url, src_tag, title) in candidates[:2]:
        try:
            vr = requests.get(dl_url, timeout=30)
            if not (vr.ok and len(vr.content) > 60000):
                continue
            raw_mp4 = f'raw_clip_{idx}.mp4'
            open(raw_mp4, 'wb').write(vr.content)
            rel = transcode_and_verify_video(idx, raw_mp4, need_dur, sc, src_tag, title)
            if rel:
                used_media_ids.add(vid)
                return rel
        except Exception as e:
            print(f'Scene {idx+1} stock verify warn:', e, flush=True)
    return ''

def gen_ai_image(idx, sc, run_qc=True):
    global gate2_retries
    prompt = str(sc.get('visual_spec') or sc.get('narration') or '').strip()
    out_rel = f'scenes/scene_{idx}.jpg'
    out_abs = os.path.join('engine/public', out_rel)
    best_score = -1.0
    best_bytes = None
    max_tries = 2 if (is_long or not run_qc) else 3

    for attempt in range(max_tries):
        try:
            r = requests.post(
                gen_scene_url,
                headers={'x-cb-token': cb_token},
                json={'prompt': prompt, 'job_id': job_id, 'aspect': '16:9' if is_long else '9:16', 'format': fmt},
                timeout=55,
            )
            if not (r.ok and r.headers.get('content-type', '').startswith('image/') and len(r.content) > 8000):
                continue
            im = ImageOps.fit(Image.open(io.BytesIO(r.content)).convert('RGB'), (W, H), method=Image.Resampling.LANCZOS)
            if not image_has_detail(im) and attempt < max_tries - 1:
                prompt = f'Cinematic dark moody editorial scene depicting: {sc.get("narration", "")}, dramatic lighting, rich detail, zero text'
                gate2_retries += 1
                continue
            buf = io.BytesIO()
            im.save(buf, 'JPEG', quality=91)
            full_bytes = buf.getvalue()
            src = r.headers.get('x-img-source', 'CF-FLUX')
            source_stats[src] = source_stats.get(src, 0) + 1

            score = 8.2
            passed = True
            fixed = ''
            do_qc_here = run_qc and qc_scene_url and ((not is_long) or idx < 3 or (idx % 2 == 0))
            if do_qc_here:
                time.sleep(1.1)
                thumb = im.copy()
                thumb.thumbnail((512, 512))
                tb = io.BytesIO()
                thumb.save(tb, 'JPEG', quality=78)
                qc = requests.post(
                    qc_scene_url,
                    headers={'x-cb-token': cb_token},
                    json={'job_id': job_id, 'image_b64': base64.b64encode(tb.getvalue()).decode(), 'mime': 'image/jpeg', 'narration': sc.get('narration', ''), 'visual_spec': prompt},
                    timeout=35,
                ).json()
                score = float(qc.get('score', 8.0))
                passed = bool(qc.get('pass', True)) and score >= 7.5
                fixed = str(qc.get('fixed_prompt') or '').strip()

            if score > best_score:
                best_score = score
                best_bytes = full_bytes
            if passed:
                break
            if fixed:
                prompt = fixed
            gate2_retries += 1
        except Exception as e:
            print(f'Scene {idx+1} AI img warn:', e, flush=True)

    if best_bytes:
        open(out_abs, 'wb').write(best_bytes)
        gate2_scores.append(best_score if best_score > 0 else 8.0)
        return out_rel
    return ''

for idx, sc in enumerate(scenes):
    st_f, en_f, _, seg_len = scene_timings[idx]
    m_prov = str(sc.get('media_provider') or sc.get('visual_source') or 'ai_image').lower().strip()
    m_query = str(sc.get('media_query') or sc.get('stock_query') or '').strip()
    vid_rel = ''
    img_rel = ''
    print(f'Scene {idx+1}/{len(scenes)} requested provider={m_prov} query="{m_query[:40]}"', flush=True)

    if m_prov == 'nasa_video':
        vid_rel = fetch_nasa_video(idx, m_query, seg_len, sc)
    elif m_prov == 'wikimedia_image':
        img_rel = fetch_wikimedia_image(idx, m_query, sc)
    elif m_prov == 'stock_video' and (pexels_key or pixabay_key):
        vid_rel = fetch_stock_video_clip(idx, m_query or sc.get('visual_spec'), seg_len, sc)

    # Automatic exact-match fallback to Cloudflare Flux AI whenever external media was skipped or rejected by Vision AI!
    if not vid_rel and not img_rel and gen_scene_url:
        print(f'  -> Generating exact-match Flux AI visual for scene {idx+1}...', flush=True)
        img_rel = gen_ai_image(idx, sc, run_qc=True)

    remotion_scenes.append({
        **sc,
        'startFrame': st_f,
        'endFrame': en_f,
        'videoFile': vid_rel,
        'imageFile': img_rel,
    })

if remotion_scenes:
    remotion_scenes[-1]['endFrame'] = total_frames

# 4. High-CTR Thumbnail Generation
thumb_path = 'thumbnail.jpg'
try:
    th_prompt = str(bp.get('thumbnail_prompt') or (scenes[0].get('visual_spec') if scenes else '') or bp.get('title') or 'mysterious dark ancient monolith dramatic golden lighting').strip()
    th_w, th_h = (1280, 720) if is_long else (1080, 1920)
    th_img = None
    if gen_scene_url:
        r = requests.post(
            gen_scene_url,
            headers={'x-cb-token': cb_token},
            json={'prompt': f'{th_prompt}, ultra dramatic high-contrast YouTube documentary thumbnail art, cinematic rim light, strictly zero text', 'job_id': job_id, 'aspect': '16:9' if is_long else '9:16', 'format': fmt},
            timeout=55,
        )
        if r.ok and r.headers.get('content-type', '').startswith('image/') and len(r.content) > 8000:
            th_img = ImageOps.fit(Image.open(io.BytesIO(r.content)).convert('RGB'), (th_w, th_h), method=Image.Resampling.LANCZOS)
    if th_img is None and remotion_scenes and remotion_scenes[0].get('imageFile'):
        th_img = ImageOps.fit(Image.open(os.path.join('engine/public', remotion_scenes[0]['imageFile'])).convert('RGB'), (th_w, th_h))
    if th_img is not None:
        overlay = Image.new('RGBA', (th_w, th_h), (0, 0, 0, 0))
        odraw = ImageDraw.Draw(overlay)
        for y in range(int(th_h * 0.45), th_h):
            alpha = int(215 * ((y - th_h * 0.45) / (th_h * 0.55)))
            odraw.line([(0, y), (th_w, y)], fill=(5, 7, 12, alpha))
        th_img = Image.alpha_composite(th_img.convert('RGBA'), overlay).convert('RGB')
        draw = ImageDraw.Draw(th_img)
        th_text = str(bp.get('thumbnail_headline') or bp.get('title') or '').upper().strip()
        th_words = th_text.split()[:4]
        line1 = ' '.join(th_words[:2])
        line2 = ' '.join(th_words[2:4])
        try:
            fnt = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 108 if is_long else 92)
        except Exception:
            fnt = ImageFont.load_default()
        y_base = th_h - (270 if line2 else 170)
        for li, line_txt in enumerate([line1, line2]):
            if not line_txt:
                continue
            y_pos = y_base + li * 116
            col = (245, 184, 46) if li == 1 else (248, 250, 252)
            draw.text((68 + 5, y_pos + 5), line_txt, font=fnt, fill=(0, 0, 0))
            draw.text((68, y_pos), line_txt, font=fnt, fill=col)
        th_img.save(thumb_path, 'JPEG', quality=93)
except Exception as e:
    print('Thumbnail gen warn:', e, flush=True)

remotion_words = [{'startFrame': int(round(w['start'] * FPS)), 'endFrame': max(int(round(w['start'] * FPS)) + 3, int(round(w['end'] * FPS))), 'text': w['text'], 'sceneIdx': w.get('sceneIdx', 0)} for w in all_words]
props = {
    'width': W,
    'height': H,
    'fps': FPS,
    'durationInFrames': total_frames,
    'format': fmt,
    'channelName': payload.get('channel_name', 'Beyond Known'),
    'palette': palette,
    'scenes': remotion_scenes,
    'words': remotion_words,
}
json.dump(props, open('engine/public/props.json', 'w', encoding='utf-8'))
json.dump({'total_sec': total_sec, 'music_path': music_path, 'sfx_events': sfx_events, 'is_long': is_long}, open('audio_plan.json', 'w', encoding='utf-8'))
avg_g2 = round(sum(gate2_scores) / len(gate2_scores), 2) if gate2_scores else 9.0
json.dump({
    'sources': source_stats,
    'voice': used_voice,
    'duration_sec': round(total_sec, 1),
    'word_count': len(all_words),
    'scene_count': len(remotion_scenes),
    'chapters': chapters_real,
    'gate2_score': avg_g2,
    'gate2_retries': gate2_retries,
    'has_thumbnail': os.path.exists(thumb_path),
    'final_blueprint': {
        'title': bp.get('title', ''),
        'alt_titles': bp.get('alt_titles', []),
        'thumbnail_headline': bp.get('thumbnail_headline', ''),
        'description_intro': bp.get('description_intro', ''),
        'tags': bp.get('tags', []),
        'hashtags': bp.get('hashtags', []),
        'pinned_comment': bp.get('pinned_comment', ''),
        'opening_hook': bp.get('opening_hook', ''),
    },
}, open('render_meta.json', 'w', encoding='utf-8'))
print(f'Assets v1.2 ready! {W}x{H} {total_sec:.1f}s | {len(remotion_scenes)} scenes | sources={source_stats} | Gate2={avg_g2}', flush=True)