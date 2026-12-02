import os, json, base64, time, requests

payload = json.loads(base64.b64decode(os.environ['PAYLOAD_B64']).decode('utf-8'))
fmt = payload.get('format', 'short')
bp = payload.get('blueprint') or {}

if fmt != 'long' or (bp.get('scenes') and len(bp['scenes']) >= 12):
    json.dump(bp, open('expanded_blueprint.json', 'w', encoding='utf-8'))
    print('Using provided blueprint directly:', len(bp.get('scenes') or []), 'scenes')
    raise SystemExit(0)

ai_json_url = payload.get('ai_json_url', '')
cb_token = payload.get('cb_token', '')
job_id = os.environ['JOB_ID']
outline = payload.get('long_outline') or {}
acts = outline.get('acts') or []
learning_mem = payload.get('learning_memory', '')

if not ai_json_url or not acts:
    raise RuntimeError('Missing ai_json_url or long_outline.acts for long-form documentary expansion!')

ACT_SCENES_SCHEMA = {
    'type': 'OBJECT',
    'properties': {
        'scenes': {
            'type': 'ARRAY',
            'items': {
                'type': 'OBJECT',
                'properties': {
                    'chapter_label': {'type': 'STRING'},
                    'chapter_title': {'type': 'STRING'},
                    'narration': {'type': 'STRING'},
                    'visual_component': {'type': 'STRING'},
                    'visual_source': {'type': 'STRING'},
                    'stock_query': {'type': 'STRING'},
                    'visual_spec': {'type': 'STRING'},
                    'on_screen_headline': {'type': 'STRING'},
                    'stat_value': {'type': 'STRING'},
                    'camera_motion': {'type': 'STRING'},
                    'transition': {'type': 'STRING'},
                    'sfx_cue': {'type': 'STRING'},
                    'pause_after_ms': {'type': 'INTEGER'},
                },
                'required': [
                    'chapter_label', 'chapter_title', 'narration', 'visual_component', 'visual_source',
                    'stock_query', 'visual_spec', 'on_screen_headline', 'stat_value',
                    'camera_motion', 'transition', 'sfx_cue', 'pause_after_ms'
                ]
            }
        }
    },
    'required': ['scenes']
}

all_scenes = []
prev_summary = ''

sys_prompt = (
    'You are an Emmy-caliber YouTube documentary screenwriter and visual director (style: LEMMiNO, RealLifeLore, Fern, Weird History) '
    'for the channel "Beyond Known". Write gripping, deeply researched, concrete human storytelling — ZERO fluff, ZERO "in this video", '
    'ZERO robotic AI cliches ("delve into", "tapestry", "testament to", "in conclusion"). Every sentence must carry a concrete historical, '
    'scientific, or sensory detail that holds viewer retention past 60%.'
)

for act_idx, act in enumerate(acts):
    act_num = act_idx + 1
    target_scenes = int(act.get('scene_count') or (3 if act_idx in (0, len(acts) - 1) else 5))
    target_words = int(act.get('target_words') or (target_scenes * 46))
    per_min = max(22, int(target_words / max(1, target_scenes)) - 6)
    per_max = int(target_words / max(1, target_scenes)) + 10

    user_prompt = (
        f"DOCUMENTARY TITLE: {outline.get('title', '')}\n"
        f"CORE THESIS / MYSTERY: {outline.get('core_mystery', '')}\n"
        f"OVERALL ARC: {outline.get('arc_summary', '')}\n"
        f"{learning_mem}\n\n"
        f"CURRENT ACT TO SCRIPT ({act_num} of {len(acts)}):\n"
        f"- Act Name: {act.get('act_name', f'Act {act_num}')}\n"
        f"- Beat Goal: {act.get('beat_goal', '')}\n"
        f"- Key Facts / Historical Details to Weave In: {act.get('key_facts', '')}\n"
        f"- Re-Hook / Transition into Next Act: {act.get('transition_out', '')}\n"
        f"- Previous Act Ending Context: {prev_summary or 'THIS IS THE COLD OPEN (0:00). Drop the viewer straight into the sharpest paradox or dramatic scene in sentence 1!'}\n\n"
        f"WRITE EXACTLY {target_scenes} CINEMATIC SCENES totaling ~{target_words} spoken words ({per_min} to {per_max} words per scene):\n"
        f"1. First scene of Acts 2..{len(acts)} should use visual_component='chapter_card' (with chapter_label='CHAPTER {act_num}' and short 3-4 word on_screen_headline). Other scenes use 'cinematic', 'stat_callout' (shocking real number/date in stat_value), or 'quote_card' (real historical quote).\n"
        f"2. Mix visual_source cleanly: ~45% 'stock_video' (concrete 2-3 word Pexels/Pixabay query like 'ancient ruins aerial', 'stormy dark ocean', 'medieval torch castle', 'deep space nebula') and ~55% 'ai_image' (vivid 16:9 cinematic historical/editorial scene in visual_spec with STRICTLY ZERO text, letters, numbers, or logos inside the art).\n"
        f"3. Keep on_screen_headline empty '' on regular cinematic scenes unless showing a crisp date/location stamp (<= 4 words). Put dates or big numbers in stat_value (e.g. '1090 AD', '40 MILLION', or '').\n"
        f"4. Vary camera_motion (push_in | pull_out | pan_left | pan_right | pan_up) and transition (fade | cut | whip_pan | zoom_punch).\n"
        f"5. sfx_cue: 1-2 words ('whoosh', 'bass drop', 'clock tick', 'wind', 'thunder', 'silence').\n"
        f"6. pause_after_ms: 180 to 450 (higher after dramatic reveals)."
    )

    act_data = None
    for retry in range(2):
        r = requests.post(
            ai_json_url,
            headers={'x-cb-token': cb_token},
            json={
                'job_id': job_id,
                'system': sys_prompt,
                'prompt': user_prompt,
                'schema': ACT_SCENES_SCHEMA,
                'temperature': 0.72 if retry == 0 else 0.45,
            },
            timeout=60,
        )
        if r.ok:
            j = r.json()
            if j.get('ok') and isinstance((j.get('data') or {}).get('scenes'), list) and len(j['data']['scenes']) >= 2:
                act_data = j['data']['scenes']
                break
        print(f'Act {act_num} retry {retry+1} warn:', r.status_code, r.text[:180])
        time.sleep(2.5)

    if not act_data:
        raise RuntimeError(f'Failed to script Act {act_num} of long-form documentary')

    for sc in act_data:
        sc['act_index'] = act_num
        sc['act_name'] = act.get('act_name', f'Chapter {act_num}')
        all_scenes.append(sc)
    prev_summary = ' '.join(str(s.get('narration', '')) for s in act_data[-2:])[:320]
    print(f'Act {act_num}/{len(acts)} scripted: {len(act_data)} scenes')
    time.sleep(1.5)

for idx, sc in enumerate(all_scenes):
    sc['scene_index'] = idx + 1

expanded = {
    **bp,
    'title': outline.get('title') or bp.get('title') or 'Beyond Known Documentary',
    'alt_titles': outline.get('alt_titles') or bp.get('alt_titles') or [],
    'thumbnail_headline': outline.get('thumbnail_headline') or bp.get('thumbnail_headline') or '',
    'thumbnail_prompt': outline.get('thumbnail_prompt') or bp.get('thumbnail_prompt') or '',
    'opening_hook': (all_scenes[0].get('narration', '') if all_scenes else '')[:160],
    'description_intro': outline.get('description_intro') or bp.get('description_intro') or '',
    'tags': outline.get('tags') or bp.get('tags') or [],
    'hashtags': outline.get('hashtags') or bp.get('hashtags') or ['#History', '#Mystery', '#BeyondKnown'],
    'pinned_comment': outline.get('pinned_comment') or bp.get('pinned_comment') or '',
    'scenes': all_scenes,
}
json.dump(expanded, open('expanded_blueprint.json', 'w', encoding='utf-8'))
tot_words = sum(len(str(s.get('narration', '')).split()) for s in all_scenes)
print(f'Documentary expanded cleanly: {len(all_scenes)} scenes, {tot_words} words!')