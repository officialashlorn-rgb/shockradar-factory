import os, io, re, json, glob, math, time, base64, random, hashlib, asyncio, subprocess, requests
from html import unescape as html_unescape
import edge_tts
from PIL import Image, ImageOps, ImageStat, ImageDraw, ImageFont

payload = json.loads(base64.b64decode(os.environ['PAYLOAD_B64']).decode('utf-8'))
bp = json.load(open('expanded_blueprint.json', encoding='utf-8')) if os.path.exists('expanded_blueprint.json') else (payload.get('blueprint') or {})
fmt = payload.get('format', 'short')
is_long = (fmt == 'long')
W, H = (1920, 1080) if is_long else (1080, 1920)
ASPECT_STR = '16:9' if is_long else '9:16'
FPS = 30
brand_voice = payload.get('voice_name') or 'en-US-EmmaMultilingualNeural'
gen_scene_url = payload.get('gen_scene_url', '')
qc_scene_url = payload.get('qc_scene_url', '')
asset_lookup_url = payload.get('asset_lookup_url', '')
asset_register_url = payload.get('asset_register_url', '')
cb_token = payload.get('cb_token', '')
pexels_key = (os.environ.get('PEXELS_API_KEY') or '').strip()
pixabay_key = (os.environ.get('PIXABAY_API_KEY') or '').strip()
job_id = os.environ['JOB_ID']
scenes = bp.get('scenes') or []
palette = payload.get('palette') or {'bg': '#07090F', 'accent': '#F5B82E'}
era_bible = bp.get('era_style_bible') if isinstance(bp.get('era_style_bible'), dict) else {}
era_style_suffix = str(era_bible.get('visual_style_suffix') or '').strip()
era_forbidden = str(era_bible.get('forbidden_anachronisms') or '').strip()
doc_topic = str(bp.get('title') or (payload.get('idea') or {}).get('title') or 'historical documentary').strip()

os.makedirs('assets/sfx', exist_ok=True)
os.makedirs('engine/public/scenes', exist_ok=True)
os.makedirs('engine/public/clips', exist_ok=True)

UA = {'User-Agent': 'BeyondKnownStudio/1.4 (https://youtube.com/@beyondknown_fact; contact@beyondknown.media)'}

SPACE_ALLOW_WORDS = {
    'space', 'planet', 'earth', 'moon', 'sun', 'solar', 'star', 'stars', 'galaxy', 'nebula', 'asteroid',
    'meteor', 'comet', 'orbit', 'cosmos', 'universe', 'mars', 'jupiter', 'saturn', 'venus', 'mercury',
    'black hole', 'supernova', 'eclipse', 'atmosphere', 'stratosphere', 'astronaut', 'rocket', 'satellite',
    'telescope', 'voyager', 'apollo', 'spacecraft', 'lunar', 'gravity', 'volcanic plume', 'ice age', 'horizon'
}
SPACE_BLOCK_WORDS = {
    'dinosaur', 'dinosaurs', 't-rex', 'tyrannosaurus', 'velociraptor', 'viking', 'vikings', 'roman', 'rome',
    'assassin', 'assassins', 'alamut', 'persian', 'achaemenid', 'sasanian', 'medieval', 'castle', 'knight',
    'pharaoh', 'pyramid', 'samurai', 'spartan', 'gladiator', 'emperor', 'king', 'queen', 'sword', 'battle', 'soldier'
}

def strip_html(raw):
    txt = html_unescape(str(raw or ''))
    txt = re.sub(r'<[^>]+>', ' ', txt)
    return ' '.join(txt.split()).strip()

def verify_wikimedia_license(extmeta):
    """
    Strictly verifies Wikimedia Commons extmetadata licensing.
    Returns dict with title, author, license_name, license_url, attribution_text, license_verified.
    NEVER marks unknown, non-commercial (NC), no-derivatives (ND), fair-use, or copyrighted files as verified!
    """
    if not isinstance(extmeta, dict):
        return {
            'title': '', 'author': '', 'license_name': 'Unknown', 'license_url': '',
            'attribution_text': '', 'license_verified': False, 'reject_reason': 'missing_extmetadata'
        }

    def meta_val(k):
        v = extmeta.get(k)
        return strip_html(v.get('value') if isinstance(v, dict) else v)

    lic_short = meta_val('LicenseShortName')
    lic_url = meta_val('LicenseUrl')
    usage = meta_val('UsageTerms')
    author = meta_val('Artist') or meta_val('Credit') or 'Unknown Creator'
    obj_name = meta_val('ObjectName')
    attrib_raw = meta_val('Attribution')
    attrib_req = meta_val('AttributionRequired').lower()
    copyrighted = meta_val('Copyrighted').lower()

    low_all = f"{lic_short} {usage} {lic_url}".lower()

    # Hard block restrictive or unverifiable licenses
    if not lic_short:
        return {'title': obj_name, 'author': author, 'license_name': 'Unknown', 'license_url': lic_url, 'attribution_text': '', 'license_verified': False, 'reject_reason': 'empty_license'}

    blocked_tokens = ('non-commercial', 'noncommercial', '-nc', 'nc-', 'no-derivatives', 'noderivatives', '-nd', 'nd-', 'fair use', 'all rights reserved', 'copyrighted free use?no')
    if any(bt in low_all for bt in blocked_tokens):
        return {'title': obj_name, 'author': author, 'license_name': lic_short, 'license_url': lic_url, 'attribution_text': '', 'license_verified': False, 'reject_reason': f'restricted_license:{lic_short}'}

    is_pd = bool(re.search(r'\b(public\s*domain|pd[-_\s]|pd$|cc0)\b', low_all)) or copyrighted == 'false'
    is_cc_open = bool(re.search(r'\bcc[-\s]?by(?:[-\s]?sa)?\b', low_all))

    verified = bool(is_pd or is_cc_open)
    if not verified:
        return {'title': obj_name, 'author': author, 'license_name': lic_short, 'license_url': lic_url, 'attribution_text': '', 'license_verified': False, 'reject_reason': f'unverified_license:{lic_short}'}

    attrib_text = attrib_raw or f"{obj_name or 'Archival Image'} by {author[:80]} ({lic_short})"
    if attrib_req == 'true' and author.lower() == 'unknown creator' and not attrib_raw:
        # Attribution explicitly required yet no creator metadata -> play safe, mark unverified
        return {'title': obj_name, 'author': author, 'license_name': lic_short, 'license_url': lic_url, 'attribution_text': attrib_text, 'license_verified': False, 'reject_reason': 'missing_required_author'}

    return {
        'title': obj_name,
        'author': author[:120],
        'license_name': lic_short[:80],
        'license_url': lic_url[:260],
        'attribution_text': attrib_text[:240],
        'license_verified': True,
        'reject_reason': '',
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

PHONETIC_FIXES = [
    (r'\b([A-Z][a-z]+)-i\s+', r'\1 eh '),  # Persian/Arabic ezafe (e.g., Hassan-i Sabbah -> Hassan eh Sabbah)
    (r'\bNizari\b', 'Nee-zah-ree'),
    (r'\bIsmailis\b', 'Iss-mah-ee-lees'),
    (r'\bIsmaili\b', 'Iss-mah-ee-lee'),
    (r'\bAlborz\b', 'Al-borz'),
    (r'\bAlamut\b', 'Ah-lah-moot'),
    (r'\bAchaemenids\b', 'Ah-kee-meh-nidz'),
    (r'\bAchaemenid\b', 'Ah-kee-meh-nid'),
    (r'\bSasanian\b', 'Sah-sah-nee-un'),
    (r'\bKhosrow\b', 'Khos-roh'),
    (r'\bQanat\b', 'Kah-naht'),
    (r'\bQanats\b', 'Kah-nahts'),
    (r'\bYakhchal\b', 'Yahk-chahl'),
    (r'\bSeljuk\b', 'Sell-jook'),
    (r'\bSeljuks\b', 'Sell-jooks'),
    (r'\bKhwarazm\b', 'Kwah-rah-zem'),
    (r'\bAntikythera\b', 'An-tee-kih-theer-ah'),
    (r'\bDerinkuyu\b', 'Deh-rin-koo-yoo'),
    (r'\bCarrhae\b', 'Kar-ee'),
    (r'\bMohenjo-daro\b', 'Mo-hen-jo dah-ro'),
    (r'\bBCE\b', 'B C E'),
    (r'\bBC\b', 'B C'),
    (r'\bAD\b', 'A D'),
    (r'\blead\s+(ball|balls|bullet|bullets|shot|musket|slug|pipe|pipes|metal|weight|weights|ingot|poisoning)\b', r'led \1'),
    (r'\b(molten|heavy|solid|pure|melted)\s+lead\b', r'\1 led'),
    (r'\bJani\s+Beg\b', 'Jah-nee Beg'),
    (r'\bKhan\b', 'Kahn'),
    (r'\bGenoese\b', 'Jen-oh-eez'),
    (r'\bCaffa\b', 'Kaf-fah'),
    (r'\bTrebuchet\b', 'Treb-yoo-shay'),
    (r'\bScutum\b', 'Skoo-tum'),
    (r'\bKopis\b', 'Koh-pis'),
    (r'\bIsandlwana\b', 'Ee-sahn-dlwah-nah'),
]

ROMAN_ORDINALS = {
    'I': 'the First', 'II': 'the Second', 'III': 'the Third', 'IV': 'the Fourth', 'V': 'the Fifth',
    'VI': 'the Sixth', 'VII': 'the Seventh', 'VIII': 'the Eighth', 'IX': 'the Ninth', 'X': 'the Tenth',
    'XI': 'the Eleventh', 'XII': 'the Twelfth', 'XIII': 'the Thirteenth', 'XIV': 'the Fourteenth',
    'XV': 'the Fifteenth', 'XVI': 'the Sixteenth',
}
ROMAN_NON_RULER = {
    'Act', 'Chapter', 'Part', 'World', 'War', 'Phase', 'Stage', 'Section', 'Book', 'Volume', 'Century',
    'The', 'And', 'But', 'For', 'When', 'While', 'Where', 'In', 'Of', 'To', 'On', 'At', 'By', 'From', 'With',
}

def _replace_roman_ruler(m):
    name, num = m.group(1), m.group(2)
    if name in ROMAN_NON_RULER or num not in ROMAN_ORDINALS:
        return m.group(0)
    return f'{name} {ROMAN_ORDINALS[num]}'

def tts_pronounce_clean(text):
    t = ' '.join(str(text or '').replace('\r', ' ').split())
    t = re.sub(r'\$(\d+(?:\.\d+)?)M\b', r'\1 million dollars', t)
    t = re.sub(r'\$(\d+(?:\.\d+)?)B\b', r'\1 billion dollars', t)
    # Convert royal/emperor Roman numerals (e.g., "Justinian I" -> "Justinian the First", "Philip IV" -> "Philip the Fourth")
    t = re.sub(r'\b([A-Z][a-z]{2,})\s+(XVI|XV|XIV|XIII|XII|XI|IX|VIII|VII|VI|IV|III|II|X|V|I)\b', _replace_roman_ruler, t)
    for pat, repl in PHONETIC_FIXES:
        t = re.sub(pat, repl, t)
    return t

def align_clean_captions(raw_nar, w_rel, seg_dur, is_first_scene=False):
    """
    Always renders clean display words from raw_nar (never phonetic TTS spellings like 'Nee-zah-ree'),
    while locking timing tightly to real Edge-TTS WordBoundary timestamps!
    """
    raw_toks = [w.strip() for w in str(raw_nar or '').split() if w.strip()]
    if not raw_toks:
        return []
    shift0 = max(0.0, (w_rel[0][0] - 0.04)) if (is_first_scene and w_rel and w_rel[0][0] > 0.08) else 0.0

    # Exact 1-to-1 match when phonetic expansion didn't change token count
    if w_rel and len(w_rel) == len(raw_toks):
        out = []
        for (ws, we, _), clean_w in zip(w_rel, raw_toks):
            adj_s = max(0.0, ws - shift0)
            adj_e = max(adj_s + 0.08, we - shift0)
            out.append((adj_s, adj_e, clean_w))
        return out

    # Proportional alignment locked strictly to the actual spoken window [span_start, span_end]
    span_start = max(0.0, w_rel[0][0] - shift0) if w_rel else 0.0
    span_end = max(span_start + 0.3, (w_rel[-1][1] - shift0) if w_rel else seg_dur)
    span_dur = max(0.25, span_end - span_start)
    weights = [max(2.0, float(len(re.sub(r'[^a-zA-Z0-9]', '', w)))) for w in raw_toks]
    tot_w = max(1.0, sum(weights))
    out = []
    acc = span_start
    for w, wt in zip(raw_toks, weights):
        dw = span_dur * (wt / tot_w)
        out.append((acc, max(acc + 0.08, acc + dw), w))
        acc += dw
    return out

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

# =========================================================
# 1. SINGLE CONSISTENT NATURAL NARRATOR & REAL AUDIO TIMING (100% PRESERVED)
# =========================================================
concat_list = []
all_words = []
scene_timings = []
chapters_real = []
seen_acts = set()
cursor_sec = 0.0
used_voice = brand_voice
n_total_scenes = max(1, len(scenes))

for idx, sc in enumerate(scenes):
    raw_nar = ' '.join(str(sc.get('narration', '')).replace('\r', ' ').split()) or 'Watch closely.'
    spoken_nar = tts_pronounce_clean(raw_nar)
    # Subtle natural pacing variation on Shorts: brisker hook (+6%), steady build (+4%), deliberate dramatic climax (+0%)!
    if is_long:
        scene_rate = '+0%'
    elif idx == 0:
        scene_rate = '+6%'
    elif idx >= max(1, n_total_scenes - 2):
        scene_rate = '+0%'
    else:
        scene_rate = '+4%'

    raw_mp3 = f'tts_{idx}.mp3'
    wav_out = f'tts_{idx}.wav'
    w_rel = []
    tts_ok = False
    for cand in list(dict.fromkeys([brand_voice, 'en-US-EmmaMultilingualNeural', 'en-US-AvaMultilingualNeural', 'en-US-AriaNeural', 'en-US-JennyNeural'])):
        try:
            w_rel = asyncio.run(synth_scene_tts(spoken_nar, raw_mp3, cand, scene_rate))
            if os.path.exists(raw_mp3) and os.path.getsize(raw_mp3) > 800:
                tts_ok = True
                used_voice = cand
                break
        except Exception as e:
            print('TTS retry:', cand, e, flush=True)

    target_d = 4.0 if is_long else 2.8
    if tts_ok:
        is_first = (idx == 0)
        is_last_short = (not is_long and idx == len(scenes) - 1)
        if is_first or is_last_short:
            af_parts = []
            if is_first:
                af_parts.append('silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.04')
            if is_last_short:
                # Trim trailing Edge-TTS dead air on final Short scene so video ends cleanly with zero awkward freeze
                af_parts.append('areverse,silenceremove=start_periods=1:start_threshold=-42dB:start_silence=0.05,areverse')
            tr = subprocess.run(['ffmpeg', '-y', '-i', raw_mp3, '-af', ','.join(af_parts), '-ar', '44100', '-ac', '2', wav_out], capture_output=True)
            if tr.returncode != 0 or probe_dur(wav_out, 0.0) < 0.35:
                subprocess.run(['ffmpeg', '-y', '-i', raw_mp3, '-ar', '44100', '-ac', '2', wav_out], check=True)
        else:
            subprocess.run(['ffmpeg', '-y', '-i', raw_mp3, '-ar', '44100', '-ac', '2', wav_out], check=True)
    else:
        raise RuntimeError(f'TTS_FAILED_SCENE_{idx+1}: All 5 Edge-TTS female voices failed; aborted to prevent dead-silence segment!')

    seg_dur = probe_dur(wav_out, target_d)
    default_pause = 220 if is_long else 55
    max_pause = 0.55 if is_long else 0.12
    pause_sec = min(max_pause, max(0.0, float(sc.get('pause_after_ms') if sc.get('pause_after_ms') is not None else default_pause) / 1000.0))
    if not is_long and idx == len(scenes) - 1:
        pause_sec = 0.0

    concat_list.append(wav_out)
    if pause_sec > 0.045:
        sil_wav = f'sil_{idx}.wav'
        subprocess.run(['ffmpeg', '-y', '-f', 'lavfi', '-t', f'{pause_sec:.3f}', '-i', 'anullsrc=r=44100:cl=stereo', sil_wav], check=True)
        concat_list.append(sil_wav)

    aligned_words = align_clean_captions(raw_nar, w_rel, seg_dur, is_first_scene=(idx == 0))
    for (adj_s, adj_e, clean_wt) in aligned_words:
        all_words.append({'start': cursor_sec + adj_s, 'end': cursor_sec + adj_e, 'text': clean_wt, 'sceneIdx': idx})

    act_idx = sc.get('act_index')
    if is_long and act_idx and act_idx not in seen_acts:
        seen_acts.add(act_idx)
        mm = int(cursor_sec // 60)
        ss = int(cursor_sec % 60)
        ch_title = str(sc.get('act_name') or sc.get('chapter_title') or sc.get('on_screen_headline') or f'Part {act_idx}').strip()
        chapters_real.append({'ts': f'{mm:02d}:{ss:02d}', 'title': ch_title[:48]})

    st_f = 0 if idx == 0 else scene_timings[-1][1]
    en_f = max(st_f + 24, int(round((cursor_sec + seg_dur + pause_sec) * FPS)))
    scene_timings.append((st_f, en_f, cursor_sec, seg_dur + pause_sec))
    cursor_sec += (seg_dur + pause_sec)

with open('voice_concat.txt', 'w') as cf:
    for p in concat_list:
        cf.write(f"file '{os.path.abspath(p)}'\n")
subprocess.run(['ffmpeg', '-y', '-f', 'concat', '-safe', '0', '-i', 'voice_concat.txt', '-af', 'highpass=f=75,acompressor=threshold=-18dB:ratio=2.8:attack=5:release=60,loudnorm=I=-14:TP=-1.5:LRA=8', '-ar', '44100', '-ac', '2', 'voice_master.wav'], check=True)
total_sec = max(cursor_sec + (0.40 if is_long else 0.05), probe_dur('voice_master.wav', cursor_sec) + (0.30 if is_long else 0.04))
total_frames = int(math.ceil(total_sec * FPS))
print(f'Master audio locked: {total_sec:.1f}s ({total_frames} frames, {len(all_words)} words, {len(scenes)} shots)', flush=True)

# =========================================================
# 2. SFX + MUSIC BED (SCALED CLEANLY FOR 45-60 SHOTS)
# =========================================================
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
    raw_cue = str(sc.get('sfx_cue') or ('silence' if is_long else 'whoosh')).strip()
    if 'silence' in raw_cue.lower() or 'none' in raw_cue.lower() or not raw_cue:
        continue
    # On 45-60 shot long-form documentaries, keep SFX tastefully spaced (always on chapter/stat/quote or >= 12s apart)
    ts_ms = int(round(scene_timings[idx][2] * 1000))
    is_special = str(sc.get('visual_component') or '') in ('chapter_card', 'stat_callout', 'quote_card') or idx == 0
    if is_long and not is_special and sfx_events and (ts_ms - sfx_events[-1]['ms']) < 11000:
        continue
    toks = [t for t in re.findall(r'[a-z0-9]+', raw_cue.lower()) if t not in SFX_STOP]
    slug = '_'.join(toks[:2])[:28] or 'whoosh'
    sfx_path = f'assets/sfx/{slug}.mp3'
    if not valid_audio(sfx_path):
        synth_sfx(' '.join(toks[:2]) or 'whoosh', sfx_path)
    sfx_events.append({'ms': ts_ms, 'path': os.path.abspath(sfx_path)})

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

# =========================================================
# 3. ASSET REGISTRY (LOCAL + D1 CROSS-PROJECT) + VERIFIED MULTI-SOURCE MEDIA
# =========================================================
source_stats = {}
used_media_ids = set()
gate2_scores = []
gate2_retries = 0
remotion_scenes = []

# Intra-job Asset Registry: key -> {'asset_id', 'imageFile', 'videoFile', 'meta'}
local_registry_by_key = {}
local_registry_by_sig = {}
job_registered_assets = []
verified_attributions = []
seen_attrib_urls = set()

def record_job_asset(asset_entry, asset_key='', sig_key=''):
    job_registered_assets.append(asset_entry)
    if asset_key:
        local_registry_by_key[asset_key] = asset_entry
    if sig_key:
        local_registry_by_sig[sig_key] = asset_entry
    if asset_entry.get('source_type') in ('WIKIMEDIA', 'NASA', 'MET_MUSEUM') and asset_entry.get('license_verified'):
        u_key = asset_entry.get('file_page_url') or asset_entry.get('remote_url') or asset_entry.get('title')
        if u_key and u_key not in seen_attrib_urls:
            seen_attrib_urls.add(u_key)
            verified_attributions.append({
                'title': asset_entry.get('title', ''),
                'file_page_url': asset_entry.get('file_page_url', ''),
                'author': asset_entry.get('author', ''),
                'license_name': asset_entry.get('license_name', ''),
                'license_url': asset_entry.get('license_url', ''),
                'attribution_text': asset_entry.get('attribution_text', ''),
                'source_type': asset_entry.get('source_type', ''),
            })

def image_has_detail(im):
    try:
        st = ImageStat.Stat(im.convert('RGB'))
        return (sum(st.stddev) / 3.0) >= 18.0
    except Exception:
        return True

def verify_external_media_with_ai(pil_img, sc, provider_name, source_title):
    """Strict AI Vision Relevance Gate with Era Anachronism Awareness."""
    if not qc_scene_url:
        return False, 0.0
    try:
        time.sleep(0.8)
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
                'historical_period': str(sc.get('historical_period') or era_bible.get('period_label') or ''),
                'visual_context': str(sc.get('visual_context') or era_bible.get('visual_context') or ''),
                'forbidden_anachronisms': str(sc.get('forbidden_elements') or era_forbidden),
                'image_b64': base64.b64encode(tb.getvalue()).decode(),
                'mime': 'image/jpeg',
                'narration': sc.get('narration', ''),
                'visual_spec': sc.get('visual_spec', ''),
            },
            timeout=35,
        )
        if r.ok:
            qc = r.json()
            if qc.get('vision_unavailable'):
                # Gemini Vision rate-limited momentarily -> strict lexical title overlap check (0 CF neurons!)
                q_toks = set(w for w in re.findall(r'[a-z]{4,}', f"{sc.get('media_query', '')} {sc.get('narration', '')} {doc_topic}".lower()))
                t_toks = set(w for w in re.findall(r'[a-z]{4,}', str(source_title or '').lower()))
                if len(q_toks & t_toks) >= 2:
                    print(f'  Lexical Relevance [{provider_name}] "{source_title[:42]}" -> PASS (vision busy, {len(q_toks & t_toks)} keyword hits)', flush=True)
                    return True, 7.8
                return False, 5.0
            sc_val = float(qc.get('score', 5.0))
            ok = bool(qc.get('pass', False)) and sc_val >= 7.6
            print(f'  AI Relevance [{provider_name}] "{source_title[:42]}" -> pass={ok} score={sc_val} ({qc.get("flaws", [])[:1]})', flush=True)
            return ok, sc_val
    except Exception as e:
        print(f'  AI Relevance warn [{provider_name}]:', e, flush=True)
    return False, 0.0

def lookup_cross_project_asset(idx, sc, m_query):
    """Optional cross-project D1 Asset Registry lookup. Never blocks rendering on error; AI Vision verifies relevance."""
    if not asset_lookup_url:
        return None
    q_text = m_query or str(sc.get('visual_spec') or '')[:100]
    if not q_text.strip():
        return None
    try:
        r = requests.post(
            asset_lookup_url,
            headers={'x-cb-token': cb_token},
            json={
                'job_id': job_id,
                'aspect': ASPECT_STR,
                'topic': doc_topic,
                'query': q_text,
                'exclude_ids': list(used_media_ids)[:60],
            },
            timeout=10,
        )
        if not r.ok:
            return None
        matches = (r.json().get('matches') or [])[:2]
        for m in matches:
            aid = str(m.get('asset_id') or '')
            rurl = str(m.get('remote_url') or '')
            if not aid or not rurl or aid in used_media_ids or not m.get('license_verified'):
                continue
            if str(m.get('source_type') or '') == 'NASA' and not is_nasa_domain_safe(sc.get('narration', ''), q_text):
                continue
            # Only reuse image assets safely across projects via fast download + AI Vision relevance check
            if rurl.lower().endswith(('.mp4', '.mov', '.webm')):
                continue
            ir = requests.get(rurl, headers=UA, timeout=18)
            if not (ir.ok and len(ir.content) > 12000):
                continue
            im = Image.open(io.BytesIO(ir.content)).convert('RGB')
            if min(im.size) < 420 or not image_has_detail(im):
                continue
            ok, sc_val = verify_external_media_with_ai(im, sc, f"REGISTRY-{m.get('source_type', 'ASSET')}", str(m.get('title') or q_text))
            if ok:
                out_rel = f'scenes/scene_{idx}.jpg'
                out_abs = os.path.join('engine/public', out_rel)
                ImageOps.fit(im, (W, H), method=Image.Resampling.LANCZOS).save(out_abs, 'JPEG', quality=91)
                used_media_ids.add(aid)
                source_stats['REGISTRY-REUSE'] = source_stats.get('REGISTRY-REUSE', 0) + 1
                gate2_scores.append(sc_val)
                return {
                    'asset_id': aid,
                    'file_path': out_rel,
                    'imageFile': out_rel,
                    'videoFile': '',
                    'remote_url': rurl,
                    'source_type': str(m.get('source_type') or 'WIKIMEDIA'),
                    'topic': doc_topic,
                    'query': q_text,
                    'description': str(m.get('description') or ''),
                    'title': str(m.get('title') or ''),
                    'file_page_url': str(m.get('file_page_url') or ''),
                    'author': str(m.get('author') or ''),
                    'license_name': str(m.get('license_name') or ''),
                    'license_url': str(m.get('license_url') or ''),
                    'attribution_text': str(m.get('attribution_text') or ''),
                    'license_verified': True,
                    'reuse_allowed': True,
                    'width': W,
                    'height': H,
                }
    except Exception as e:
        print(f'  Registry lookup skipped (non-fatal): {e}', flush=True)
    return None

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
    """100% FREE Keyless NASA Video API — Domain-guarded, Public Domain verified, AI Vision verified!"""
    if not is_nasa_domain_safe(sc.get('narration', ''), query):
        print(f'Scene {idx+1}: NASA blocked by domain safety guard (not a space/cosmos scene).', flush=True)
        return None
    clean_q = ' '.join(re.findall(r'[a-zA-Z0-9]+', str(query or ''))[:4]) or 'earth from space'
    try:
        r = requests.get('https://images-api.nasa.gov/search', params={'q': clean_q, 'media_type': 'video', 'page_size': 6}, headers=UA, timeout=15)
        if not r.ok:
            return None
        items = ((r.json().get('collection') or {}).get('items') or [])[:4]
        for it in items:
            d0 = (it.get('data') or [{}])[0]
            raw_nid = str(d0.get('nasa_id') or '')
            nid = f"nasa_{raw_nid}"
            title = str(d0.get('title') or clean_q)
            if not raw_nid or nid in used_media_ids:
                continue
            href = it.get('href')
            if not href:
                continue
            ar = requests.get(href, headers=UA, timeout=12)
            if not ar.ok:
                continue
            assets = [u for u in ar.json() if isinstance(u, str) and u.lower().endswith('.mp4')]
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
                page_url = f"https://images.nasa.gov/details/{raw_nid}"
                return {
                    'asset_id': nid,
                    'file_path': rel,
                    'imageFile': '',
                    'videoFile': rel,
                    'remote_url': mp4_url,
                    'source_type': 'NASA',
                    'topic': doc_topic,
                    'query': clean_q,
                    'description': str(d0.get('description') or title)[:220],
                    'title': title[:140],
                    'file_page_url': page_url,
                    'author': 'NASA',
                    'license_name': 'Public domain (NASA)',
                    'license_url': 'https://www.nasa.gov/nasa-brand-center/images-and-media/',
                    'attribution_text': f'"{title[:90]}" — Courtesy of NASA ({page_url})',
                    'license_verified': True,
                    'reuse_allowed': True,
                    'width': W,
                    'height': H,
                }
    except Exception as e:
        print(f'Scene {idx+1} NASA warn:', e, flush=True)
    return None

def fetch_wikimedia_image(idx, query, sc):
    """100% FREE Keyless Wikimedia Commons with STRICT extmetadata license verification + attribution capture."""
    clean_q = ' '.join(re.findall(r'[a-zA-Z0-9]+', str(query or ''))[:4])
    if not clean_q:
        return None
    out_rel = f'scenes/scene_{idx}.jpg'
    out_abs = os.path.join('engine/public', out_rel)
    try:
        r = requests.get(
            'https://commons.wikimedia.org/w/api.php',
            params={'action': 'query', 'list': 'search', 'srnamespace': 6, 'srsearch': f'{clean_q} filetype:bitmap', 'srlimit': 8, 'format': 'json'},
            headers=UA,
            timeout=12,
        )
        if not r.ok:
            return None
        hits = ((r.json().get('query') or {}).get('search') or [])[:3]
        for h in hits:
            ftitle = str(h.get('title') or '')
            if not ftitle or ftitle in used_media_ids or ftitle.lower().endswith(('.svg', '.gif', '.pdf', '.tif')):
                continue
            ir = requests.get(
                'https://commons.wikimedia.org/w/api.php',
                params={
                    'action': 'query',
                    'titles': ftitle,
                    'prop': 'imageinfo',
                    'iiprop': 'url|size|mime|extmetadata',
                    'iiurlwidth': 1600,
                    'format': 'json',
                },
                headers=UA,
                timeout=12,
            )
            if not ir.ok:
                continue
            for pg in ((ir.json().get('query') or {}).get('pages') or {}).values():
                ii = (pg.get('imageinfo') or [{}])[0]
                u = ii.get('thumburl') or ii.get('url') or ''
                file_page_url = str(ii.get('descriptionurl') or f"https://commons.wikimedia.org/wiki/{ftitle.replace(' ', '_')}")
                mime = str(ii.get('mime') or '')
                if not u or not mime.startswith('image/'):
                    continue

                # STRICT LICENSE VERIFICATION BEFORE DOWNLOADING!
                lic_info = verify_wikimedia_license(ii.get('extmetadata') or {})
                if not lic_info['license_verified']:
                    print(f'  Wikimedia skipped (unverified license: {lic_info["reject_reason"]}) -> {ftitle[:50]}', flush=True)
                    continue

                img_r = requests.get(u, headers=UA, timeout=20)
                if not (img_r.ok and len(img_r.content) > 15000):
                    continue
                im = Image.open(io.BytesIO(img_r.content)).convert('RGB')
                if min(im.size) < 420 or not image_has_detail(im):
                    continue
                display_title = lic_info['title'] or ftitle.replace('File:', '')
                ok, sc_val = verify_external_media_with_ai(im, sc, 'WIKIMEDIA-IMG', display_title)
                if ok:
                    im_fit = ImageOps.fit(im, (W, H), method=Image.Resampling.LANCZOS)
                    im_fit.save(out_abs, 'JPEG', quality=92)
                    used_media_ids.add(ftitle)
                    aid = 'wm_' + hashlib.sha1(ftitle.encode('utf-8')).hexdigest()[:14]
                    used_media_ids.add(aid)
                    source_stats['WIKIMEDIA'] = source_stats.get('WIKIMEDIA', 0) + 1
                    gate2_scores.append(sc_val)
                    return {
                        'asset_id': aid,
                        'file_path': out_rel,
                        'imageFile': out_rel,
                        'videoFile': '',
                        'remote_url': u,
                        'source_type': 'WIKIMEDIA',
                        'topic': doc_topic,
                        'query': clean_q,
                        'description': str(sc.get('visual_spec') or '')[:220],
                        'title': display_title[:140],
                        'file_page_url': file_page_url,
                        'author': lic_info['author'],
                        'license_name': lic_info['license_name'],
                        'license_url': lic_info['license_url'],
                        'attribution_text': lic_info['attribution_text'],
                        'license_verified': True,
                        'reuse_allowed': True,
                        'width': W,
                        'height': H,
                    }
    except Exception as e:
        print(f'Scene {idx+1} Wikimedia warn:', e, flush=True)
    return None

def verify_met_museum_object(obj):
    """Strictly verifies The Met Museum Open Access CC0 Public Domain metadata."""
    if not isinstance(obj, dict) or obj.get('isPublicDomain') is not True:
        return {'license_verified': False, 'reject_reason': 'not_public_domain'}
    img_url = str(obj.get('primaryImageSmall') or obj.get('primaryImage') or '').strip()
    if not img_url.startswith('http'):
        return {'license_verified': False, 'reject_reason': 'missing_image_url'}
    title = str(obj.get('title') or 'Archival Artifact').strip()[:140]
    author = str(obj.get('artistDisplayName') or obj.get('culture') or obj.get('department') or 'The Metropolitan Museum of Art').strip()[:120]
    page_url = str(obj.get('objectURL') or 'https://www.metmuseum.org/art/collection').strip()
    return {
        'license_verified': True,
        'image_url': img_url,
        'title': title,
        'author': author,
        'file_page_url': page_url,
        'license_name': 'CC0 Public Domain (The Met)',
        'license_url': 'https://creativecommons.org/publicdomain/zero/1.0/',
        'attribution_text': f'"{title[:80]}" — {author[:60]} (CC0, The Met)',
    }

def fetch_met_museum_image(idx, query, sc):
    """100% FREE Keyless Met Museum Open Access API (CC0 Public Domain artifacts/art + AI Vision QC!)."""
    clean_q = ' '.join(re.findall(r'[a-zA-Z0-9]+', str(query or ''))[:4])
    if not clean_q:
        return None
    out_rel = f'scenes/scene_{idx}.jpg'
    out_abs = os.path.join('engine/public', out_rel)
    try:
        r = requests.get(
            'https://collectionapi.metmuseum.org/public/collection/v1/search',
            params={'hasImages': 'true', 'isPublicDomain': 'true', 'q': clean_q},
            headers=UA,
            timeout=12,
        )
        if not r.ok:
            return None
        oids = (r.json().get('objectIDs') or [])[:3]
        for oid in oids:
            aid = f'met_{oid}'
            if aid in used_media_ids:
                continue
            orr = requests.get(f'https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}', headers=UA, timeout=10)
            if not orr.ok:
                continue
            meta = verify_met_museum_object(orr.json())
            if not meta.get('license_verified'):
                continue
            ir = requests.get(meta['image_url'], headers=UA, timeout=18)
            if not (ir.ok and len(ir.content) > 14000):
                continue
            im = Image.open(io.BytesIO(ir.content)).convert('RGB')
            if min(im.size) < 420 or not image_has_detail(im):
                continue
            ok, sc_val = verify_external_media_with_ai(im, sc, 'MET-MUSEUM', meta['title'])
            if ok:
                ImageOps.fit(im, (W, H), method=Image.Resampling.LANCZOS).save(out_abs, 'JPEG', quality=92)
                used_media_ids.add(aid)
                source_stats['MET_MUSEUM'] = source_stats.get('MET_MUSEUM', 0) + 1
                gate2_scores.append(sc_val)
                return {
                    'asset_id': aid,
                    'file_path': out_rel,
                    'imageFile': out_rel,
                    'videoFile': '',
                    'remote_url': meta['image_url'],
                    'source_type': 'MET_MUSEUM',
                    'topic': doc_topic,
                    'query': clean_q,
                    'description': str(sc.get('visual_spec') or '')[:220],
                    'title': meta['title'],
                    'file_page_url': meta['file_page_url'],
                    'author': meta['author'],
                    'license_name': meta['license_name'],
                    'license_url': meta['license_url'],
                    'attribution_text': meta['attribution_text'],
                    'license_verified': True,
                    'reuse_allowed': True,
                    'width': W,
                    'height': H,
                }
    except Exception as e:
        print(f'Scene {idx+1} Met Museum warn:', e, flush=True)
    return None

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
                        candidates.append((vid, files[0]['link'], 'PEXELS-VID', clean_q, str(v.get('url') or ''), str((v.get('user') or {}).get('name') or 'Pexels')))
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
                        candidates.append((vid, cand['url'], 'PIXABAY-VID', str(h.get('tags') or clean_q), str(h.get('pageURL') or ''), str(h.get('user') or 'Pixabay')))
        except Exception as e:
            print(f'Scene {idx+1} Pixabay warn:', e, flush=True)

    for (vid, dl_url, src_tag, title, page_url, author) in candidates[:2]:
        try:
            vr = requests.get(dl_url, timeout=30)
            if not (vr.ok and len(vr.content) > 60000):
                continue
            raw_mp4 = f'raw_clip_{idx}.mp4'
            open(raw_mp4, 'wb').write(vr.content)
            rel = transcode_and_verify_video(idx, raw_mp4, need_dur, sc, src_tag, title)
            if rel:
                used_media_ids.add(vid)
                return {
                    'asset_id': vid,
                    'file_path': rel,
                    'imageFile': '',
                    'videoFile': rel,
                    'remote_url': dl_url,
                    'source_type': src_tag.replace('-VID', ''),
                    'topic': doc_topic,
                    'query': clean_q,
                    'description': title[:200],
                    'title': title[:140],
                    'file_page_url': page_url,
                    'author': author,
                    'license_name': f'{src_tag.replace("-VID", "")} Free License',
                    'license_url': page_url,
                    'attribution_text': f'{title[:80]} via {src_tag.replace("-VID", "")} ({author})',
                    'license_verified': True,
                    'reuse_allowed': True,
                    'width': W,
                    'height': H,
                }
        except Exception as e:
            print(f'Scene {idx+1} stock verify warn:', e, flush=True)
    return None

def fetch_stock_photo(idx, query, sc):
    """100% Zero-Neuron High-Res Pexels/Pixabay Stock Photo Backup with AI/Lexical Verification."""
    orient = 'landscape' if is_long else 'portrait'
    clean_q = ' '.join(re.findall(r'[a-zA-Z0-9]+', str(query or ''))[:3])
    if not clean_q:
        return None
    out_rel = f'scenes/scene_{idx}.jpg'
    out_abs = os.path.join('engine/public', out_rel)
    cands = []
    if pexels_key:
        try:
            r = requests.get('https://api.pexels.com/v1/search', params={'query': clean_q, 'orientation': orient, 'per_page': 4}, headers={'Authorization': pexels_key}, timeout=12)
            if r.ok:
                for ph in (r.json().get('photos') or [])[:3]:
                    pid = f'pxp_{ph.get("id")}'
                    u = (ph.get('src') or {}).get('large2x') or (ph.get('src') or {}).get('large') or ''
                    if pid not in used_media_ids and u:
                        cands.append((pid, u, 'PEXELS-IMG', str(ph.get('alt') or clean_q), str(ph.get('url') or ''), str(ph.get('photographer') or 'Pexels')))
        except Exception:
            pass
    if not cands and pixabay_key:
        try:
            r = requests.get('https://pixabay.com/api/', params={'key': pixabay_key, 'q': clean_q, 'image_type': 'photo', 'orientation': 'horizontal' if is_long else 'vertical', 'per_page': 4}, timeout=12)
            if r.ok:
                for h in (r.json().get('hits') or [])[:3]:
                    pid = f'pbp_{h.get("id")}'
                    u = h.get('largeImageURL') or h.get('webformatURL') or ''
                    if pid not in used_media_ids and u:
                        cands.append((pid, u, 'PIXABAY-IMG', str(h.get('tags') or clean_q), str(h.get('pageURL') or ''), str(h.get('user') or 'Pixabay')))
        except Exception:
            pass
    for (pid, img_u, src_tag, title, page_url, author) in cands[:2]:
        try:
            ir = requests.get(img_u, headers=UA, timeout=18)
            if not (ir.ok and len(ir.content) > 12000):
                continue
            im = Image.open(io.BytesIO(ir.content)).convert('RGB')
            if min(im.size) < 420 or not image_has_detail(im):
                continue
            ok, sc_val = verify_external_media_with_ai(im, sc, src_tag, title)
            if ok:
                ImageOps.fit(im, (W, H), method=Image.Resampling.LANCZOS).save(out_abs, 'JPEG', quality=91)
                used_media_ids.add(pid)
                source_stats[src_tag] = source_stats.get(src_tag, 0) + 1
                gate2_scores.append(sc_val)
                return {
                    'asset_id': pid, 'file_path': out_rel, 'imageFile': out_rel, 'videoFile': '',
                    'remote_url': img_u, 'source_type': src_tag.replace('-IMG', ''), 'topic': doc_topic,
                    'query': clean_q, 'description': title[:200], 'title': title[:140], 'file_page_url': page_url,
                    'author': author, 'license_name': f'{src_tag.replace("-IMG", "")} Free License', 'license_url': page_url,
                    'attribution_text': f'{title[:80]} via {src_tag.replace("-IMG", "")} ({author})',
                    'license_verified': True, 'reuse_allowed': True, 'width': W, 'height': H,
                }
        except Exception:
            pass
    return None

cf_neurons_exhausted = False
cf_quota_error_msg = ''
flux_calls_used = 0
MAX_FLUX_CALLS = int(payload.get('max_flux_calls') or (72 if is_long else 14))   # Pool-scaled cap (full 4-step FLUX quality!)
THUMB_FLUX_RESERVE = 2 if (is_long and MAX_FLUX_CALLS >= 12) else (1 if MAX_FLUX_CALLS >= 6 else 0)
SCENE_FLUX_BUDGET = max(1, MAX_FLUX_CALLS - THUMB_FLUX_RESERVE)
MAX_FLUX_RETRIES = max(8, min(28, int(SCENE_FLUX_BUDGET * 0.34)))  # Dedicated retry reserve across ALL Acts (1..4)!
qc_hard_rejected = 0

def gen_ai_image(idx, sc, run_qc=True):
    global gate2_retries, cf_neurons_exhausted, cf_quota_error_msg, flux_calls_used, qc_hard_rejected
    if cf_neurons_exhausted or flux_calls_used >= SCENE_FLUX_BUDGET:
        if flux_calls_used >= SCENE_FLUX_BUDGET:
            print(f'Scene {idx+1}: Scene Flux budget reached ({flux_calls_used}/{SCENE_FLUX_BUDGET}); switching to zero-neuron media.', flush=True)
        return None
    period_lbl = str(sc.get('historical_period') or era_bible.get('period_label') or '').strip()
    raw_prompt = str(sc.get('visual_spec') or sc.get('narration') or '').strip()
    prompt = f'{period_lbl}: {raw_prompt}' if (period_lbl and period_lbl.lower()[:12] not in raw_prompt.lower()) else raw_prompt
    out_rel = f'scenes/scene_{idx}.jpg'
    out_abs = os.path.join('engine/public', out_rel)
    best_score = -1.0
    best_bytes = None
    best_src = 'CF-FLUX'
    # Always allow up to 3 attempts when spare budget exists or critical anachronism occurs (Vision QC runs on 100% of frames!)
    max_tries = 3 if (run_qc and bool(qc_scene_url)) else 1

    for attempt in range(max_tries):
        if flux_calls_used >= SCENE_FLUX_BUDGET or cf_neurons_exhausted:
            break
        try:
            r = requests.post(
                gen_scene_url,
                headers={'x-cb-token': cb_token},
                json={
                    'prompt': prompt,
                    'period': period_lbl,
                    'style_suffix': era_style_suffix,
                    'job_id': job_id,
                    'aspect': ASPECT_STR,
                    'format': fmt,
                },
                timeout=55,
            )
            if r.status_code == 429 or ('4006' in r.text) or ('CF_NEURONS_EXHAUSTED' in r.text) or ('CF_POOL_EXHAUSTED' in r.text) or ('CF_NO_ACCOUNTS' in r.text):
                cf_neurons_exhausted = True
                cf_quota_error_msg = r.text[:260]
                print(f'CRITICAL: Cloudflare AI pool depleted on scene {idx+1}! Activating circuit breaker.', flush=True)
                return None
            if not (r.ok and r.headers.get('content-type', '').startswith('image/') and len(r.content) > 8000):
                print(f'Scene {idx+1} Flux non-image response HTTP {r.status_code}: {r.text[:140]}', flush=True)
                continue
            best_src = r.headers.get('x-img-source', 'CF-FLUX')
            if best_src.startswith('CF-'):
                flux_calls_used += 1
            im = ImageOps.fit(Image.open(io.BytesIO(r.content)).convert('RGB'), (W, H), method=Image.Resampling.LANCZOS)
            if not image_has_detail(im) and attempt < max_tries - 1:
                prompt = f'{period_lbl}: Dramatic historical epic film still depicting {sc.get("narration", "")}, authentic period architecture and costumes, rich physical detail'
                gate2_retries += 1
                continue
            buf = io.BytesIO()
            im.save(buf, 'JPEG', quality=91)
            full_bytes = buf.getvalue()
            source_stats[best_src] = source_stats.get(best_src, 0) + 1

            score = 8.0
            passed = True
            fixed = ''
            flaws = []
            # 100% FULL-VIDEO VISION QC: Inspect EVERY scene AND every retry (0 CF neurons via Gemini Vision!)
            if run_qc and bool(qc_scene_url):
                time.sleep(0.45)
                thumb = im.copy()
                thumb.thumbnail((512, 512))
                tb = io.BytesIO()
                thumb.save(tb, 'JPEG', quality=78)
                qc = requests.post(
                    qc_scene_url,
                    headers={'x-cb-token': cb_token},
                    json={
                        'job_id': job_id,
                        'image_b64': base64.b64encode(tb.getvalue()).decode(),
                        'mime': 'image/jpeg',
                        'narration': sc.get('narration', ''),
                        'visual_spec': prompt,
                        'historical_period': period_lbl,
                        'visual_context': str(sc.get('visual_context') or era_bible.get('visual_context') or ''),
                        'forbidden_anachronisms': str(sc.get('forbidden_elements') or era_forbidden),
                    },
                    timeout=40,
                ).json()
                score = float(qc.get('score', 6.5))
                passed = bool(qc.get('pass', False)) and score >= 7.6
                fixed = str(qc.get('fixed_prompt') or '').strip()
                flaws = qc.get('flaws') or []
                print(f'  Vision QC Scene {idx+1} try {attempt+1}: pass={passed} score={score} flaws={flaws[:2]}', flush=True)

            if score > best_score:
                best_score = score
                best_bytes = full_bytes
            if passed:
                break

            # Smart budget-aware retry: ALWAYS retry critical anachronisms (score <= 5.5) if any FLUX slot remains!
            remaining_scenes = max(0, len(scenes) - idx - 1)
            spare_flux = (SCENE_FLUX_BUDGET - flux_calls_used) - remaining_scenes
            is_critical_defect = (score <= 5.5)
            can_do_next = (attempt < max_tries - 1) and (flux_calls_used < SCENE_FLUX_BUDGET) and ((is_critical_defect and gate2_retries < MAX_FLUX_RETRIES + 6) or (spare_flux >= 1 and gate2_retries < MAX_FLUX_RETRIES))
            if not can_do_next:
                break
            if fixed:
                prompt = f'{period_lbl}: {fixed}' if (period_lbl and period_lbl.lower()[:12] not in fixed.lower()) else fixed
            else:
                prompt = f'{period_lbl}: Wide atmospheric historical epic scene matching {sc.get("narration", "")[:140]}, authentic period objects only, empty natural sky'
            gate2_retries += 1
        except Exception as e:
            print(f'Scene {idx+1} AI img warn:', e, flush=True)

    # HARD ANACHRONISM SHIELD: Never ship a catastrophically broken frame (score <= 5.5: airplane, WW2 helmet, modern shopfront, gibberish text)!
    if best_bytes and best_score <= 5.5:
        qc_hard_rejected += 1
        print(f'  HARD REJECT Scene {idx+1}: best Vision QC score={best_score} <= 5.5 (anachronism/defect blocked! Falling back to verified media/same-Act donor).', flush=True)
        return None

    if best_bytes:
        open(out_abs, 'wb').write(best_bytes)
        gate2_scores.append(best_score if best_score > 0 else 8.0)
        aid = f"ai_{job_id}_{idx}"
        return {
            'asset_id': aid,
            'file_path': out_rel,
            'imageFile': out_rel,
            'videoFile': '',
            'remote_url': '',  # Populated with Release URL in upload step if asset_key is set
            'source_type': best_src,
            'topic': doc_topic,
            'query': str(sc.get('asset_key') or '') or prompt[:60],
            'description': prompt[:240],
            'title': str(sc.get('asset_key') or f'scene_{idx+1}'),
            'file_page_url': '',
            'author': 'Beyond Known Studio (AI)',
            'license_name': 'Original AI Asset',
            'license_url': '',
            'attribution_text': '',
            'license_verified': True,
            'reuse_allowed': bool(sc.get('asset_key')),
            'asset_key': str(sc.get('asset_key') or ''),
            'width': W,
            'height': H,
        }
    return None

# =========================================================
# 3b. PRE-GENERATE DEDICATED HERO THUMBNAIL BACKGROUND FIRST (NEVER STARVED BY SCENES!)
# =========================================================
dedicated_thumb_img = None
th_w, th_h = (1280, 720) if is_long else (1080, 1920)
if gen_scene_url and not cf_neurons_exhausted and THUMB_FLUX_RESERVE > 0:
    th_base_prompt = str(bp.get('thumbnail_prompt') or bp.get('title') or '').strip()
    if th_base_prompt:
        th_cur_prompt = f'{th_base_prompt}, dramatic wide cinematic documentary hero shot, main focal subject positioned in upper-right and center-right with darker atmospheric negative space in bottom-left for clean framing, high contrast, authentic physical realism, dramatic rim lighting'
        for th_try in range(min(2, THUMB_FLUX_RESERVE)):
            try:
                tr = requests.post(
                    gen_scene_url,
                    headers={'x-cb-token': cb_token},
                    json={
                        'prompt': th_cur_prompt,
                        'period': str(era_bible.get('period_label') or ''),
                        'style_suffix': era_style_suffix,
                        'job_id': job_id,
                        'aspect': ASPECT_STR,
                        'format': fmt,
                    },
                    timeout=55,
                )
                if tr.status_code == 429 or ('4006' in tr.text) or ('CF_POOL_EXHAUSTED' in tr.text) or ('CF_NO_ACCOUNTS' in tr.text):
                    cf_neurons_exhausted = True
                    cf_quota_error_msg = tr.text[:260]
                    break
                if tr.ok and tr.headers.get('content-type', '').startswith('image/') and len(tr.content) > 8000:
                    th_src = tr.headers.get('x-img-source', 'CF-POOL')
                    if th_src.startswith('CF-'):
                        flux_calls_used += 1
                    cand_th = ImageOps.fit(Image.open(io.BytesIO(tr.content)).convert('RGB'), (th_w, th_h), method=Image.Resampling.LANCZOS)
                    dedicated_thumb_img = cand_th
                    # Free Gemini Vision QC on Hero Thumbnail (catches garbled AI letters or weak/weird focal subject!)
                    if qc_scene_url and th_try == 0 and THUMB_FLUX_RESERVE >= 2:
                        t_sm = cand_th.copy()
                        t_sm.thumbnail((512, 512))
                        tb_io = io.BytesIO()
                        t_sm.save(tb_io, 'JPEG', quality=80)
                        tqc = requests.post(
                            qc_scene_url,
                            headers={'x-cb-token': cb_token},
                            json={
                                'job_id': job_id,
                                'image_b64': base64.b64encode(tb_io.getvalue()).decode(),
                                'mime': 'image/jpeg',
                                'narration': f"YouTube Documentary Hero Thumbnail for: {bp.get('title', '')}",
                                'visual_spec': th_cur_prompt,
                                'historical_period': str(era_bible.get('period_label') or ''),
                                'visual_context': str(era_bible.get('visual_context') or ''),
                                'forbidden_anachronisms': era_forbidden,
                            },
                            timeout=30,
                        ).json()
                        t_sc = float(tqc.get('score', 8.2))
                        t_ok = bool(tqc.get('pass', True)) and t_sc >= 7.6
                        print(f'Hero Thumbnail QC -> pass={t_ok} score={t_sc}', flush=True)
                        if t_ok:
                            break
                        if str(tqc.get('fixed_prompt') or '').strip():
                            th_cur_prompt = str(tqc['fixed_prompt']).strip()
                    else:
                        break
            except Exception as te:
                print('Hero Thumbnail pre-gen warn:', te, flush=True)
        # Recalculate exact remaining scene budget after thumbnail used 1 (or 2) slots!
        SCENE_FLUX_BUDGET = max(flux_calls_used, MAX_FLUX_CALLS)
        print(f'Hero Thumbnail locked={dedicated_thumb_img is not None} | remaining scene FLUX budget={max(0, SCENE_FLUX_BUDGET - flux_calls_used)}', flush=True)

# =========================================================
# 4. MAIN SHOT ASSET LOOP (100% UNIQUE PER-SHOT VISUALS, ZERO RANDOM RECYCLING!)
# =========================================================
intra_reuses = 0
local_asset_use_count = {}
MAX_REUSES_PER_ASSET = 1

for idx, sc in enumerate(scenes):
    st_f, en_f, _, seg_len = scene_timings[idx]
    m_prov = str(sc.get('media_provider') or sc.get('visual_source') or 'ai_image').lower().strip()
    m_query = str(sc.get('media_query') or sc.get('stock_query') or '').strip()
    ak = re.sub(r'[^a-z0-9_]+', '_', str(sc.get('asset_key') or '').lower()).strip('_')
    rk = re.sub(r'[^a-z0-9_]+', '_', str(sc.get('reuse_asset_key') or '').lower()).strip('_')
    sig_key = f"{m_prov}:{(m_query or str(sc.get('visual_spec') or '')[:90]).lower().strip()}"

    chosen = None

    # A) Intra-job explicit reuse via reuse_asset_key OR exact deduplication signature (capped at max 1 callback per asset!)
    if rk and rk in local_registry_by_key:
        cand_r = local_registry_by_key[rk]
        cid = str(cand_r.get('asset_id') or rk)
        prev_sc = remotion_scenes[-1] if remotion_scenes else {}
        is_back_to_back = (cand_r.get('imageFile') and cand_r.get('imageFile') == prev_sc.get('imageFile')) or (cand_r.get('videoFile') and cand_r.get('videoFile') == prev_sc.get('videoFile'))
        if local_asset_use_count.get(cid, 0) < MAX_REUSES_PER_ASSET and not is_back_to_back:
            chosen = cand_r
            local_asset_use_count[cid] = local_asset_use_count.get(cid, 0) + 1
            intra_reuses += 1
            source_stats['INTRA-REUSE'] = source_stats.get('INTRA-REUSE', 0) + 1
            print(f'Scene {idx+1}/{len(scenes)}: Reused local asset_key="{rk}" -> {chosen.get("imageFile") or chosen.get("videoFile")}', flush=True)
    elif sig_key in local_registry_by_sig and idx > 0:
        prev_sc = remotion_scenes[-1]
        cand_dup = local_registry_by_sig[sig_key]
        cid = str(cand_dup.get('asset_id') or sig_key)
        if local_asset_use_count.get(cid, 0) < MAX_REUSES_PER_ASSET and ((cand_dup.get('imageFile') != prev_sc.get('imageFile')) or (cand_dup.get('videoFile') != prev_sc.get('videoFile'))):
            chosen = cand_dup
            local_asset_use_count[cid] = local_asset_use_count.get(cid, 0) + 1
            intra_reuses += 1
            source_stats['INTRA-REUSE'] = source_stats.get('INTRA-REUSE', 0) + 1
            print(f'Scene {idx+1}/{len(scenes)}: Deduplicated identical visual asset -> {chosen.get("imageFile") or chosen.get("videoFile")}', flush=True)

    # B) Cross-project D1 Asset Registry lookup (only for archival/external or reusable key scenes, max 10 lookups/job)
    if chosen is None and asset_lookup_url and m_prov in ('wikimedia_image', 'ai_image') and (idx < 25 or bool(ak)):
        if m_prov == 'wikimedia_image' or (ak and is_long):
            reg_hit = lookup_cross_project_asset(idx, sc, m_query or ak.replace('_', ' '))
            if reg_hit:
                chosen = reg_hit
                record_job_asset(chosen, asset_key=ak, sig_key=sig_key)

    # C) Fresh fetch from requested media_provider
    if chosen is None:
        print(f'Scene {idx+1}/{len(scenes)} provider={m_prov} query="{m_query[:40]}" key="{ak}"', flush=True)
        if m_prov == 'nasa_video':
            chosen = fetch_nasa_video(idx, m_query, seg_len, sc)
        elif m_prov == 'met_museum_image':
            chosen = fetch_met_museum_image(idx, m_query, sc)
            if chosen is None:
                chosen = fetch_wikimedia_image(idx, m_query, sc)
        elif m_prov == 'wikimedia_image':
            chosen = fetch_wikimedia_image(idx, m_query, sc)
        elif m_prov == 'stock_video' and (pexels_key or pixabay_key):
            chosen = fetch_stock_video_clip(idx, m_query or sc.get('visual_spec'), seg_len, sc)

        # Automatic exact-match fallback to Cloudflare Flux AI (bounded by SCENE_FLUX_BUDGET; 1 slot reserved for thumbnail!)
        if chosen is None and gen_scene_url and not cf_neurons_exhausted and flux_calls_used < SCENE_FLUX_BUDGET:
            print(f'  -> Generating exact-match Flux AI visual for scene {idx+1} ({flux_calls_used+1}/{SCENE_FLUX_BUDGET})...', flush=True)
            chosen = gen_ai_image(idx, sc, run_qc=True)

        # Zero-Neuron Backup: if scene Flux budget reached OR pool exhausted, pull verified real media (Stock Photo -> Wikimedia -> Met -> Stock Video)!
        if chosen is None and (cf_neurons_exhausted or flux_calls_used >= SCENE_FLUX_BUDGET):
            alt_q = m_query or ' '.join(re.findall(r'[a-zA-Z0-9]+', str(sc.get('visual_spec') or doc_topic))[:3])
            if alt_q:
                if pexels_key or pixabay_key:
                    chosen = fetch_stock_photo(idx, alt_q, sc)
                if chosen is None:
                    short_q = ' '.join(alt_q.split()[:2])
                    chosen = fetch_wikimedia_image(idx, alt_q, sc) or (fetch_wikimedia_image(idx, short_q, sc) if short_q != alt_q else None) or fetch_met_museum_image(idx, short_q or alt_q, sc)
                if chosen is None and (pexels_key or pixabay_key):
                    chosen = fetch_stock_video_clip(idx, alt_q, seg_len, sc)

        if chosen is not None:
            record_job_asset(chosen, asset_key=ak, sig_key=sig_key)

    remotion_scenes.append({
        **sc,
        'startFrame': st_f,
        'endFrame': en_f,
        'videoFile': (chosen or {}).get('videoFile', ''),
        'imageFile': (chosen or {}).get('imageFile', ''),
        'resolvedAssetId': (chosen or {}).get('asset_id', ''),
    })

if remotion_scenes:
    remotion_scenes[-1]['endFrame'] = total_frames

# =========================================================
# 4b. HARD VISUAL COVERAGE GATE (ZERO BLANK/DARK-BLUE VIDEOS EVER!)
# =========================================================
def scene_has_valid_file(rsc):
    for k in ('videoFile', 'imageFile'):
        rel = str(rsc.get(k) or '').strip()
        if rel:
            fp = os.path.join('engine/public', rel)
            if os.path.exists(fp) and os.path.getsize(fp) > 5000:
                return True
    return False

valid_visual_scenes = [rsc for rsc in remotion_scenes if scene_has_valid_file(rsc)]
coverage_ratio = (len(valid_visual_scenes) / max(1, len(remotion_scenes)))
print(f'Visual Coverage Check: {len(valid_visual_scenes)}/{len(remotion_scenes)} scenes ({coverage_ratio*100:.1f}%) | cf_exhausted={cf_neurons_exhausted}', flush=True)

min_unique_cov = 0.60 if (flux_calls_used >= SCENE_FLUX_BUDGET and not cf_neurons_exhausted) else 0.78
if coverage_ratio < min_unique_cov or len(valid_visual_scenes) < (8 if is_long else 4):
    if cf_neurons_exhausted:
        raise RuntimeError(f'CF_NEURONS_EXHAUSTED: Cloudflare 10,000 daily neurons depleted after {flux_calls_used} Flux calls (visual coverage only {len(valid_visual_scenes)}/{len(remotion_scenes)} = {coverage_ratio*100:.0f}%). Aborted before Remotion render to prevent blank video! Detail: {cf_quota_error_msg}')
    raise RuntimeError(f'VISUAL_COVERAGE_LOW: Only {len(valid_visual_scenes)}/{len(remotion_scenes)} ({coverage_ratio*100:.0f}%) scenes got valid visuals (minimum {int(min_unique_cov*100)}% required). Aborted before render!')

# Fill any rare missing shot ONLY from the nearest verified scene in the SAME Act (never pasting Act 1 props onto Act 4!)
CONTRAST_MOTION = {'push_in': 'pull_out', 'pull_out': 'push_in', 'pan_left': 'pan_right', 'pan_right': 'pan_left', 'pan_up': 'push_in', 'snap_zoom': 'pull_out'}
for i_fill, rsc in enumerate(remotion_scenes):
    if scene_has_valid_file(rsc):
        continue
    cur_act = rsc.get('act_index')
    prev_f = remotion_scenes[i_fill - 1].get('imageFile') if i_fill > 0 else ''
    same_act_donors = [
        (abs(j_d - i_fill), remotion_scenes[j_d])
        for j_d in range(len(remotion_scenes))
        if j_d != i_fill and remotion_scenes[j_d].get('act_index') == cur_act and scene_has_valid_file(remotion_scenes[j_d])
    ]
    same_act_donors.sort(key=lambda x: x[0])
    chosen_donor = next((d for _, d in same_act_donors if d.get('imageFile') and d.get('imageFile') != prev_f), same_act_donors[0][1] if same_act_donors else valid_visual_scenes[-1])
    rsc['imageFile'] = chosen_donor.get('imageFile', '')
    rsc['videoFile'] = chosen_donor.get('videoFile', '')
    rsc['camera_motion'] = CONTRAST_MOTION.get(str(chosen_donor.get('camera_motion') or 'push_in'), 'pull_out')
    print(f'Scene {i_fill+1}: used same-Act nearest fallback visual with contrasting camera motion.', flush=True)

# =========================================================
# 5. HIGH-CTR THUMBNAIL GENERATION (4-TIER GUARANTEED — NEVER MISSING!)
# =========================================================
thumb_path = 'thumbnail.jpg'
try:
    th_prompt = str(bp.get('thumbnail_prompt') or (scenes[0].get('visual_spec') if scenes else '') or bp.get('title') or 'mysterious dark ancient monolith dramatic golden lighting').strip()
    th_w, th_h = (1280, 720) if is_long else (1080, 1920)
    th_img = dedicated_thumb_img
    # Tier 1 fallback: Dedicated Flux AI Thumbnail if not pre-generated
    if th_img is None and gen_scene_url and not cf_neurons_exhausted and flux_calls_used < MAX_FLUX_CALLS:
        r = requests.post(
            gen_scene_url,
            headers={'x-cb-token': cb_token},
            json={
                'prompt': f'{th_prompt}, authentic high-contrast documentary photograph, natural dramatic rim lighting, physical realism',
                'style_suffix': era_style_suffix,
                'job_id': job_id,
                'aspect': ASPECT_STR,
                'format': fmt,
            },
            timeout=55,
        )
        if r.ok and r.headers.get('content-type', '').startswith('image/') and len(r.content) > 8000:
            if str(r.headers.get('x-img-source', '')).startswith('CF-'):
                flux_calls_used += 1
            th_img = ImageOps.fit(Image.open(io.BytesIO(r.content)).convert('RGB'), (th_w, th_h), method=Image.Resampling.LANCZOS)
            print('Dedicated Tier-1 FLUX Thumbnail generated cleanly!', flush=True)
    # Tier 2: Best available verified imageFile from ANY scene (preferring Scene 1)
    if th_img is None:
        for rsc in remotion_scenes:
            im_rel = str(rsc.get('imageFile') or '').strip()
            if im_rel and os.path.exists(os.path.join('engine/public', im_rel)):
                th_img = ImageOps.fit(Image.open(os.path.join('engine/public', im_rel)).convert('RGB'), (th_w, th_h), method=Image.Resampling.LANCZOS)
                break
    # Tier 3: Extract crisp frame from first verified videoFile via FFmpeg
    if th_img is None:
        for rsc in remotion_scenes:
            v_rel = str(rsc.get('videoFile') or '').strip()
            if v_rel and os.path.exists(os.path.join('engine/public', v_rel)):
                v_jpg = 'thumb_from_vid.jpg'
                subprocess.run(['ffmpeg', '-y', '-ss', '1.0', '-i', os.path.join('engine/public', v_rel), '-vframes', '1', '-q:v', '2', v_jpg], capture_output=True)
                if os.path.exists(v_jpg) and os.path.getsize(v_jpg) > 5000:
                    th_img = ImageOps.fit(Image.open(v_jpg).convert('RGB'), (th_w, th_h), method=Image.Resampling.LANCZOS)
                    break
    # Tier 4: Dark cinematic fallback canvas so thumbnail.jpg is 100% ALWAYS generated!
    if th_img is None:
        th_img = Image.new('RGB', (th_w, th_h), (10, 14, 24))
    if th_img is not None:
        # Two separate subtle alpha-composited gradients (bottom + gentle left) — ZERO vertical seam and preserves focal subject brightness!
        ov_bot = Image.new('RGBA', (th_w, th_h), (0, 0, 0, 0))
        dbot = ImageDraw.Draw(ov_bot)
        for y in range(int(th_h * 0.44), th_h):
            ratio = max(0.0, (y - th_h * 0.44) / (th_h * 0.56))
            alpha = int(210 * (ratio ** 1.55))
            dbot.line([(0, y), (th_w, y)], fill=(6, 8, 14, alpha))
        th_rgba = Image.alpha_composite(th_img.convert('RGBA'), ov_bot)
        ov_left = Image.new('RGBA', (th_w, th_h), (0, 0, 0, 0))
        dleft = ImageDraw.Draw(ov_left)
        for x in range(0, int(th_w * 0.42)):
            ratio = max(0.0, 1.0 - (x / (th_w * 0.42)))
            alpha = int(75 * (ratio ** 1.9))
            dleft.line([(x, 0), (x, th_h)], fill=(6, 8, 14, alpha))
        th_img = Image.alpha_composite(th_rgba, ov_left).convert('RGB')
        draw = ImageDraw.Draw(th_img)
        th_text = str(bp.get('thumbnail_headline') or bp.get('title') or '').upper().strip()
        th_words = th_text.split()[:4]
        line1 = ' '.join(th_words[:2])
        line2 = ' '.join(th_words[2:4])
        lines_to_draw = [ln for ln in (line1, line2) if ln]
        max_w = int(th_w * 0.82)
        fsize = 114 if is_long else 96
        font_path = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
        try:
            fnt = ImageFont.truetype(font_path, fsize)
            while fsize > 62 and any(draw.textbbox((0, 0), ln, font=fnt, stroke_width=6)[2] > max_w for ln in lines_to_draw):
                fsize -= 6
                fnt = ImageFont.truetype(font_path, fsize)
        except Exception:
            fnt = ImageFont.load_default()
        line_h = int(fsize * 1.14)
        total_h = line_h * len(lines_to_draw)
        y_base = th_h - total_h - (58 if is_long else 180)
        # Vertical golden editorial accent bar on the left of the headline block
        draw.rounded_rectangle([(54, y_base + 6), (68, y_base + total_h - 6)], radius=6, fill=(245, 184, 46))
        for li, line_txt in enumerate(lines_to_draw):
            y_pos = y_base + li * line_h
            col = (245, 184, 46) if (li == 1 or len(lines_to_draw) == 1) else (250, 251, 253)
            draw.text((90 + 6, y_pos + 7), line_txt, font=fnt, fill=(0, 0, 0))
            draw.text((90, y_pos), line_txt, font=fnt, fill=col, stroke_width=6, stroke_fill=(8, 10, 16))
        th_img.save(thumb_path, 'JPEG', quality=94)
except Exception as e:
    print('Thumbnail gen warn:', e, flush=True)

# =========================================================
# 6. SAVE REMOTION PROPS, AUDIO PLAN, ASSET REGISTRY REPORT & RENDER META
# =========================================================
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

# Save job asset registry report (used both locally and by upload step to register verified assets in D1!)
json.dump({
    'job_id': job_id,
    'topic': doc_topic,
    'aspect': ASPECT_STR,
    'intra_reuses': intra_reuses,
    'assets': job_registered_assets,
    'attributions': verified_attributions,
}, open('asset_registry_report.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

# Register already-permanent external assets (Wikimedia/NASA/Stock) into D1 right now (fault-tolerant)
permanent_assets = [a for a in job_registered_assets if a.get('remote_url') and a.get('license_verified')]
if asset_register_url and permanent_assets:
    try:
        rr = requests.post(
            asset_register_url,
            headers={'x-cb-token': cb_token},
            json={'job_id': job_id, 'aspect': ASPECT_STR, 'assets': permanent_assets[:40]},
            timeout=20,
        )
        print(f'Registered {len(permanent_assets)} permanent external assets in D1 Registry -> HTTP {rr.status_code}', flush=True)
    except Exception as re_err:
        print(f'D1 asset register warn (non-fatal): {re_err}', flush=True)

avg_g2 = round(sum(gate2_scores) / len(gate2_scores), 2) if gate2_scores else 9.0
json.dump({
    'sources': source_stats,
    'voice': used_voice,
    'duration_sec': round(total_sec, 1),
    'word_count': len(all_words),
    'scene_count': len(remotion_scenes),
    'unique_assets': len(job_registered_assets),
    'flux_calls': flux_calls_used,
    'intra_reuses': intra_reuses,
    'chapters': chapters_real,
    'attributions': verified_attributions,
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
}, open('render_meta.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print(f'Assets v1.4 ready! {W}x{H} {total_sec:.1f}s | {len(remotion_scenes)} shots | unique={len(job_registered_assets)} | reuses={intra_reuses} | attribs={len(verified_attributions)} | sources={source_stats}', flush=True)