import os, json, base64, time, requests

payload = json.loads(base64.b64decode(os.environ['PAYLOAD_B64']).decode('utf-8'))
fmt = payload.get('format', 'short')
is_long = (fmt == 'long')
ai_json_url = payload.get('ai_json_url', '')
cb_token = payload.get('cb_token', '')
job_id = os.environ['JOB_ID']
learning_mem = payload.get('learning_memory', '')
idea = payload.get('idea') or {}
custom_topic = str(payload.get('custom_topic') or '').strip()

def call_ai(system_txt, prompt_txt, schema, temp=0.74):
    last_err = ''
    for retry in range(3):
        try:
            r = requests.post(
                ai_json_url,
                headers={'x-cb-token': cb_token},
                json={
                    'job_id': job_id,
                    'system': system_txt,
                    'prompt': prompt_txt,
                    'schema': schema,
                    'temperature': temp if retry == 0 else max(0.35, temp - 0.2),
                },
                timeout=65,
            )
            if r.ok:
                j = r.json()
                if j.get('ok') and isinstance(j.get('data'), dict):
                    return j['data']
                last_err = str(j.get('error') or r.text[:200])
            else:
                last_err = f'HTTP {r.status_code}: {r.text[:200]}'
        except Exception as e:
            last_err = str(e)
        print(f'AI call retry {retry + 1} warn: {last_err}', flush=True)
        time.sleep(2.5)
    raise RuntimeError(f'AI script step failed: {last_err}')

MEDIA_ROUTING_RULES = """STRICT INTELLIGENT MEDIA ROUTING (CHOOSE media_provider WISELY PER SCENE!):
- "nasa_video": ONLY for real outer space, planets, Earth from orbit, asteroids, solar flares, moon, rockets, black holes, or cosmic science! STRICTLY FORBIDDEN for dinosaurs, medieval history, humans, castles, Vikings, Rome, or ground-level earth history!
- "wikimedia_image": ONLY for authentic real-world historical ruins, archaeological sites, ancient artifacts, museum statues, dinosaur fossils/skeletons, or famous historical landmarks/paintings. Use a precise 2-4 word encyclopedic search term in media_query (e.g., "Persepolis ruins Iran", "Tyrannosaurus rex skeleton", "Alamut Castle", "Roman Colosseum").
- "stock_video": For atmospheric real-world B-roll video (e.g., "dark stormy ocean", "volcano lava night", "misty mountain fortress", "desert sandstorm", "burning fire embers").
- "ai_image": For dramatic storytelling recreations, living dinosaurs in action, ancient warriors/Assassins/Vikings, shadowy interiors, or any scene requiring exact cinematic framing.
EVERY scene MUST ALSO have a vivid, text-free cinematic fallback prompt in visual_spec in case external footage is rejected by our AI Vision Relevance Judge!"""

# =========================================================
# PATH A: STANDALONE VIRAL SHORT (9:16, 28-40s, 6 SCENES)
# =========================================================
if not is_long:
    SHORT_SCHEMA = {
        'type': 'OBJECT',
        'properties': {
            'title': {'type': 'STRING'},
            'alt_titles': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
            'thumbnail_headline': {'type': 'STRING'},
            'thumbnail_prompt': {'type': 'STRING'},
            'opening_hook': {'type': 'STRING'},
            'description_intro': {'type': 'STRING'},
            'tags': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
            'hashtags': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
            'pinned_comment': {'type': 'STRING'},
            'scenes': {
                'type': 'ARRAY',
                'items': {
                    'type': 'OBJECT',
                    'properties': {
                        'scene_index': {'type': 'INTEGER'},
                        'narration': {'type': 'STRING'},
                        'visual_component': {'type': 'STRING'},
                        'media_provider': {'type': 'STRING'},
                        'media_query': {'type': 'STRING'},
                        'visual_spec': {'type': 'STRING'},
                        'on_screen_headline': {'type': 'STRING'},
                        'stat_value': {'type': 'STRING'},
                        'camera_motion': {'type': 'STRING'},
                        'transition': {'type': 'STRING'},
                        'sfx_cue': {'type': 'STRING'},
                        'pause_after_ms': {'type': 'INTEGER'},
                    },
                    'required': [
                        'scene_index', 'narration', 'visual_component', 'media_provider', 'media_query',
                        'visual_spec', 'on_screen_headline', 'stat_value', 'camera_motion', 'transition', 'sfx_cue', 'pause_after_ms'
                    ],
                },
            },
        },
        'required': ['title', 'alt_titles', 'thumbnail_headline', 'thumbnail_prompt', 'opening_hook', 'description_intro', 'tags', 'hashtags', 'pinned_comment', 'scenes'],
    }

    sys_short = (
        'You are a master YouTube Shorts viral storyteller for "Beyond Known" (style: Zack D. Films meets dark historical/scientific micro-documentary).\n'
        'RULES:\n'
        '- 100% STANDALONE (ZERO "Part 1", ZERO "Watch full video", ZERO "Subscribe for part 2").\n'
        '- EXACTLY 6 tight scenes, 70 to 92 spoken words TOTAL (~30-37 seconds).\n'
        '- SEAMLESS LOOP ENDING: End Scene 6 on a short incomplete phrase that flows grammatically right back into the first word of Scene 1.\n'
        '- ZERO AI cliches ("delve into", "tapestry", "in today\'s world"). Punchy human spoken sentences.\n'
        + MEDIA_ROUTING_RULES
    )
    prompt_short = (
        f"SELECTED STANDALONE SHORT IDEA:\n"
        f"Title/Topic: {idea.get('title') or custom_topic}\n"
        f"Opening Hook: {idea.get('hook') or ''}\n"
        f"Premise: {idea.get('premise') or custom_topic}\n"
        f"{learning_mem}\n\n"
        f"WRITE EXACTLY 6 SCENES (11 to 16 spoken words per scene, 70-92 words total):\n"
        f"- Choose media_provider intelligently per scene ('nasa_video' ONLY if space/planet/asteroid, 'wikimedia_image' ONLY if real landmark/fossil/artifact, 'stock_video' for atmospheric nature B-roll, 'ai_image' for living creatures/dinosaurs/warriors/dramatizations).\n"
        f"- Use visual_component='cinematic' on most scenes, and at most ONE 'stat_callout' for a shocking real number/date.\n"
        f"- Leave on_screen_headline empty '' on at least 3 scenes; keep <= 4 crisp words with zero duplicate headlines.\n"
        f"- tags: 14-18 clean SEO keywords (no # symbols, total under 430 chars). hashtags: 4 tags including #Shorts and #BeyondKnown."
    )
    print('Generating Standalone Short 9:16 Blueprint via /api/ai-json...', flush=True)
    bp_short = call_ai(sys_short, prompt_short, SHORT_SCHEMA, 0.78)
    for i, sc in enumerate(bp_short.get('scenes') or []):
        sc['scene_index'] = i + 1
    json.dump(bp_short, open('expanded_blueprint.json', 'w', encoding='utf-8'))
    wc = sum(len(str(s.get('narration', '')).split()) for s in (bp_short.get('scenes') or []))
    print(f'Short blueprint ready: {len(bp_short.get("scenes") or [])} scenes, {wc} words!', flush=True)
    raise SystemExit(0)

# =========================================================
# PATH B: 16:9 LONG-FORM DOCUMENTARY (4 ACTS, ~18 SCENES, 5-7 MIN)
# =========================================================
OUTLINE_SCHEMA = {
    'type': 'OBJECT',
    'properties': {
        'title': {'type': 'STRING'},
        'alt_titles': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'thumbnail_headline': {'type': 'STRING'},
        'thumbnail_prompt': {'type': 'STRING'},
        'core_mystery': {'type': 'STRING'},
        'arc_summary': {'type': 'STRING'},
        'description_intro': {'type': 'STRING'},
        'tags': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'hashtags': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'pinned_comment': {'type': 'STRING'},
        'acts': {
            'type': 'ARRAY',
            'items': {
                'type': 'OBJECT',
                'properties': {
                    'act_name': {'type': 'STRING'},
                    'scene_count': {'type': 'INTEGER'},
                    'target_words': {'type': 'INTEGER'},
                    'beat_goal': {'type': 'STRING'},
                    'key_facts': {'type': 'STRING'},
                    'transition_out': {'type': 'STRING'},
                },
                'required': ['act_name', 'scene_count', 'target_words', 'beat_goal', 'key_facts', 'transition_out'],
            },
        },
    },
    'required': ['title', 'alt_titles', 'thumbnail_headline', 'thumbnail_prompt', 'core_mystery', 'arc_summary', 'description_intro', 'tags', 'hashtags', 'pinned_comment', 'acts'],
}

outline = payload.get('long_outline')
if not outline or not outline.get('acts'):
    print('Generating 4-Act Long-Form Master Outline via /api/ai-json...', flush=True)
    sys_out = 'You are the Executive Showrunner for "Beyond Known" designing a 6-minute 16:9 YouTube Documentary built for 60%+ retention and high CTR.'
    prompt_out = (
        f"DOCUMENTARY IDEA:\nTitle/Topic: {idea.get('title') or custom_topic}\n"
        f"Hook: {idea.get('hook') or ''}\nPremise: {idea.get('premise') or custom_topic}\n"
        f"Thumbnail Direction: {idea.get('thumbnail_concept') or ''}\n{learning_mem}\n\n"
        f"DESIGN EXACTLY 4 ACTS:\n"
        f"- Act 1 (scene_count: 3, target_words: 145): Cold Open Hook (0:00-0:55)\n"
        f"- Act 2 (scene_count: 5, target_words: 260): World, Context & Escalation ending in Re-Hook #1\n"
        f"- Act 3 (scene_count: 6, target_words: 310): Investigation, Evidence & Core Hidden Twist\n"
        f"- Act 4 (scene_count: 4, target_words: 210): Aftermath, Modern Echo & Haunting Final Line\n"
        f"Provide title (45-62 chars, ZERO 'Part 1'), 2 alt_titles, 2-4 word thumbnail_headline, text-free 16:9 thumbnail_prompt, 3-sentence SEO description_intro, 16-22 comma-ready tags (<460 chars), 4 hashtags, and 1 debate pinned_comment."
    )
    outline = call_ai(sys_out, prompt_out, OUTLINE_SCHEMA, 0.72)

acts = outline.get('acts') or []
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
                    'media_provider': {'type': 'STRING'},
                    'media_query': {'type': 'STRING'},
                    'visual_spec': {'type': 'STRING'},
                    'on_screen_headline': {'type': 'STRING'},
                    'stat_value': {'type': 'STRING'},
                    'camera_motion': {'type': 'STRING'},
                    'transition': {'type': 'STRING'},
                    'sfx_cue': {'type': 'STRING'},
                    'pause_after_ms': {'type': 'INTEGER'},
                },
                'required': [
                    'chapter_label', 'chapter_title', 'narration', 'visual_component', 'media_provider',
                    'media_query', 'visual_spec', 'on_screen_headline', 'stat_value',
                    'camera_motion', 'transition', 'sfx_cue', 'pause_after_ms'
                ]
            }
        }
    },
    'required': ['scenes']
}

all_scenes = []
prev_summary = ''
sys_act = (
    'You are an Emmy-caliber YouTube documentary screenwriter & visual director (LEMMiNO, RealLifeLore, Fern) for "Beyond Known". '
    'Write gripping, deeply researched concrete human storytelling — ZERO fluff, ZERO "in this video", ZERO AI cliches.\n'
    + MEDIA_ROUTING_RULES
)

for act_idx, act in enumerate(acts):
    act_num = act_idx + 1
    target_scenes = int(act.get('scene_count') or (3 if act_idx in (0, len(acts) - 1) else 5))
    target_words = int(act.get('target_words') or (target_scenes * 46))
    per_min = max(22, int(target_words / max(1, target_scenes)) - 6)
    per_max = int(target_words / max(1, target_scenes)) + 10

    prompt_act = (
        f"DOCUMENTARY TITLE: {outline.get('title', '')}\n"
        f"CORE MYSTERY: {outline.get('core_mystery', '')}\n"
        f"OVERALL ARC: {outline.get('arc_summary', '')}\n{learning_mem}\n\n"
        f"CURRENT ACT ({act_num}/{len(acts)}): {act.get('act_name', f'Act {act_num}')}\n"
        f"- Goal: {act.get('beat_goal', '')}\n"
        f"- Key Facts: {act.get('key_facts', '')}\n"
        f"- Transition Out: {act.get('transition_out', '')}\n"
        f"- Previous Context: {prev_summary or 'COLD OPEN (0:00) — drop straight into the sharpest dramatic scene!'}\n\n"
        f"WRITE EXACTLY {target_scenes} SCENES (~{target_words} words total, {per_min}-{per_max} words/scene):\n"
        f"1. First scene of Acts 2..{len(acts)} uses visual_component='chapter_card' (chapter_label='CHAPTER {act_num}'). Others use 'cinematic', 'stat_callout', or 'quote_card'.\n"
        f"2. Pick the BEST media_provider for each scene ('nasa_video' ONLY for space/planets/cosmos, 'wikimedia_image' for real ruins/artifacts/fossils/landmarks, 'stock_video' for nature/moody B-roll, 'ai_image' for dramatizations/creatures/warriors). ALWAYS fill visual_spec (16:9 dark cinematic, ZERO text) as backup.\n"
        f"3. Keep on_screen_headline empty '' unless crisp date/chapter stamp (<= 4 words). Put dates/big numbers in stat_value."
    )
    print(f'Scripting Documentary Act {act_num}/{len(acts)}...', flush=True)
    act_res = call_ai(sys_act, prompt_act, ACT_SCENES_SCHEMA, 0.72)
    act_scenes = act_res.get('scenes') or []
    for sc in act_scenes:
        sc['act_index'] = act_num
        sc['act_name'] = act.get('act_name', f'Chapter {act_num}')
        all_scenes.append(sc)
    prev_summary = ' '.join(str(s.get('narration', '')) for s in act_scenes[-2:])[:320]
    time.sleep(1.5)

for idx, sc in enumerate(all_scenes):
    sc['scene_index'] = idx + 1

expanded = {
    'title': outline.get('title') or 'Beyond Known Documentary',
    'alt_titles': outline.get('alt_titles') or [],
    'thumbnail_headline': outline.get('thumbnail_headline') or '',
    'thumbnail_prompt': outline.get('thumbnail_prompt') or '',
    'opening_hook': (all_scenes[0].get('narration', '') if all_scenes else '')[:160],
    'description_intro': outline.get('description_intro') or '',
    'tags': outline.get('tags') or [],
    'hashtags': outline.get('hashtags') or ['#History', '#Mystery', '#BeyondKnown'],
    'pinned_comment': outline.get('pinned_comment') or '',
    'scenes': all_scenes,
}
json.dump(expanded, open('expanded_blueprint.json', 'w', encoding='utf-8'))
tot_words = sum(len(str(s.get('narration', '')).split()) for s in all_scenes)
print(f'Documentary expanded cleanly: {len(all_scenes)} scenes, {tot_words} words!', flush=True)