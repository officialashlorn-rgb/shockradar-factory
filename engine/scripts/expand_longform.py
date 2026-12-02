import os, json, base64, time, re, requests

payload = json.loads(base64.b64decode(os.environ['PAYLOAD_B64']).decode('utf-8'))
fmt = payload.get('format', 'short')
is_long = (fmt == 'long')
ai_json_url = payload.get('ai_json_url', '')
cb_token = payload.get('cb_token', '')
job_id = os.environ['JOB_ID']
learning_mem = payload.get('learning_memory', '')
idea = payload.get('idea') or {}
custom_topic = str(payload.get('custom_topic') or '').strip()

# Backward compatibility: if a complete pre-built blueprint is explicitly provided, pass it straight to validation
provided_bp = payload.get('blueprint')
if isinstance(provided_bp, dict) and isinstance(provided_bp.get('scenes'), list) and len(provided_bp['scenes']) >= (4 if not is_long else 10):
    json.dump(provided_bp, open('expanded_blueprint.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print(f'Using provided blueprint directly: {len(provided_bp["scenes"])} scenes (format={fmt})', flush=True)
    raise SystemExit(0)

def call_ai(system_txt, prompt_txt, schema, temp=0.72, max_tokens=6144):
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
                    'temperature': temp if retry == 0 else max(0.32, temp - 0.2),
                    'max_tokens': max_tokens,
                },
                timeout=75,
            )
            if r.ok:
                j = r.json()
                if j.get('ok') and isinstance(j.get('data'), dict):
                    return j['data']
                last_err = str(j.get('error') or r.text[:220])
            else:
                last_err = f'HTTP {r.status_code}: {r.text[:220]}'
        except Exception as e:
            last_err = str(e)
        print(f'AI call retry {retry + 1} warn: {last_err}', flush=True)
        time.sleep(2.5)
    raise RuntimeError(f'AI script step failed: {last_err}')

MEDIA_ROUTING_RULES = """STRICT INTELLIGENT MEDIA ROUTING (CHOOSE media_provider WISELY PER SHOT!):
- "nasa_video": ONLY for real outer space, planets, Earth from orbit, asteroids, solar flares, moon, rockets, black holes, or upper atmosphere! STRICTLY FORBIDDEN for dinosaurs, medieval history, ancient empires, humans, castles, Vikings, Rome, Persia, or ground-level earth history!
- "wikimedia_image": For authentic real-world historical ruins, archaeological sites, ancient coins/artifacts, museum objects, historical manuscripts, real scientific photos (tree rings, ice cores, glaciers, micrographs, calderas), or famous landmarks. Use a precise 2-4 word encyclopedic search term in media_query (e.g., "Theodosian Walls Constantinople", "Khosrow I drachm coin", "Colle Gnifetti glacier", "tree rings cross section").
- "stock_video": For atmospheric real-world B-roll video (e.g., "dark stormy ocean", "misty mountain ridge", "burning embers", "snowy pine forest").
- "ai_image": For period-accurate historical reconstructions, human scenes, cities, battles, interiors, or dramatic storytelling moments requiring exact framing.
EVERY shot MUST ALSO have a vivid, period-accurate, text-free cinematic fallback prompt in visual_spec in case external media fails license/relevance checks!"""

# =========================================================
# PATH A: STANDALONE VIRAL SHORT (9:16, 28-40s, 6 SCENES) — 100% PRESERVED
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
        'You are a master YouTube Shorts viral storyteller for "Beyond Known Fact" (style: sharp, credible, high-retention historical & Earth-science micro-documentary).\n'
        'STRICT VIRAL STORYTELLING RULES:\n'
        '- 100% STANDALONE (ZERO "Part 1", ZERO "Watch full video", ZERO "Subscribe for part 2").\n'
        '- EXACTLY 6 tight scenes, 72 to 94 spoken words TOTAL (~30-37 seconds).\n'
        '- SCENE 1 = BELIEF-REVERSAL HOOK: Immediately flip what the viewer assumes to be true in the VERY FIRST sentence AND explicitly name the concrete recognizable subject (exact sea, empire, event, or creature) so the viewer instantly knows what this is about!\n'
        '- COMPLETE SENTENCES PER SCENE: Each scene narration MUST be a complete, grammatically self-contained sentence or full clause. NEVER split one phrase awkwardly across two scenes.\n'
        '- COMPLETE, SATISFYING SCIENTIFIC PAYOFF ENDING (NO BROKEN CUT-OFF LOOPS!): Scenes 5 and 6 MUST genuinely answer the mystery/hook with the real scientific or historical resolution and end on a punchy, COMPLETE closing sentence ending with a period. STRICTLY FORBIDDEN to end on a dangling cut-off phrase like "because of", "which is why", "and that is how", or any unfinished preposition!\n'
        '- SCIENTIFIC & VISUAL PRECISION: Never exaggerate debated science as absolute extremes; match visual_spec colors and time-of-day LITERALLY to the narration (e.g. blazing sun = bright daytime sky, NEVER night moon; white salt = bright white crystals, NEVER black rock). In prehistoric or ancient scenes, strictly exclude modern ships, harbors, docks, roads, and buildings.\n'
        '- ZERO AI cliches ("delve into", "tapestry", "in today\'s world").\n'
        + MEDIA_ROUTING_RULES
    )
    prompt_short = (
        f"SELECTED STANDALONE SHORT IDEA:\n"
        f"Title/Topic: {idea.get('title') or custom_topic}\n"
        f"Opening Hook Direction: {idea.get('hook') or ''}\n"
        f"Premise: {idea.get('premise') or custom_topic}\n"
        f"{learning_mem}\n\n"
        f"WRITE EXACTLY 6 SCENES (12 to 16 spoken words per scene, 72-94 words total):\n"
        f"1. Scene 1 MUST use the belief-reversal hook technique (challenging a common assumption in sentence 1) AND explicitly name the real subject/place/phenomenon.\n"
        f"2. Scenes 2-4 escalate the real cause and concrete scale with grounded accuracy.\n"
        f"3. Scenes 5-6 deliver the full answer/payoff and end with a complete, memorable closing sentence (ending cleanly with a period — ZERO dangling fragments like 'because of').\n"
        f"4. Choose media_provider intelligently per scene ('nasa_video' ONLY if space/planet/asteroid, 'wikimedia_image' ONLY if real landmark/fossil/artifact, 'stock_video' for atmospheric nature B-roll, 'ai_image' for prehistoric/ancient reconstructions with ZERO modern ships/docks/buildings).\n"
        f"5. Use visual_component='cinematic' on most scenes, and at most ONE 'stat_callout' — keep units 100% consistent (NEVER write '2km' in stat_value and 'Miles' in on_screen_headline!).\n"
        f"6. Leave on_screen_headline empty '' on at least 3 scenes; keep <= 4 crisp words with zero duplicate headlines.\n"
        f"7. tags: 14-18 clean SEO keywords (no # symbols, total under 430 chars). hashtags: 4 tags including #Shorts and #BeyondKnownFact."
    )
    print('Generating Standalone Short 9:16 Blueprint via /api/ai-json...', flush=True)
    best_short = None
    best_wc = -1
    cur_prompt = prompt_short
    for s_try in range(3):
        cand = call_ai(sys_short, cur_prompt, SHORT_SCHEMA, 0.76 if s_try == 0 else 0.55, 3600)
        sc_list = cand.get('scenes') or []
        wc_try = sum(len(str(s.get('narration', '')).split()) for s in sc_list)
        print(f'Short draft try {s_try + 1}: {len(sc_list)} scenes, {wc_try} words', flush=True)
        if wc_try > best_wc:
            best_wc = wc_try
            best_short = cand
        last_nar = str((sc_list[-1] if sc_list else {}).get('narration') or '').strip()
        dangling_end = bool(re.search(r'(?:\b(?:because of|because|which is why|and that is why|and that\'s why|so that|leading to|due to|until|when|where|with|from|into|of|to|for|and|but|or|that)|[,;:\-\u2014])$', last_nar.lower()))
        if len(sc_list) >= 5 and 58 <= wc_try <= 115 and not dangling_end:
            break
        fix_reasons = []
        if wc_try < 58 or wc_try > 115:
            fix_reasons.append(f"Word count was {wc_try} words (MUST be 72 to 94 words across 6 scenes, 12-16 words per scene).")
        if dangling_end:
            fix_reasons.append(f'Scene 6 ended on an unfinished dangling phrase ("{last_nar[-55:]}"). Rewrite Scene 6 as a COMPLETE, satisfying closing sentence ending with a period!')
        cur_prompt = prompt_short + "\n\nCRITICAL FIX REQUIRED: " + " ".join(fix_reasons)
        time.sleep(1.5)

    bp_short = best_short or {}
    bp_short['schema_version'] = '2.0'
    bp_short['target_format'] = 'short'
    for i, sc in enumerate(bp_short.get('scenes') or []):
        sc['scene_index'] = i + 1
        sc.setdefault('asset_key', '')
        sc.setdefault('reuse_asset_key', '')
    json.dump(bp_short, open('expanded_blueprint.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    wc = sum(len(str(s.get('narration', '')).split()) for s in (bp_short.get('scenes') or []))
    print(f'Short blueprint ready: {len(bp_short.get("scenes") or [])} scenes, {wc} words!', flush=True)
    raise SystemExit(0)

# =========================================================
# PATH B: 16:9 LONG-FORM DOCUMENTARY (8-10 MIN, 1200-1500 WORDS, 45-60 SHOTS)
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
        'era_style_bible': {
            'type': 'OBJECT',
            'properties': {
                'period_label': {'type': 'STRING'},
                'visual_style_suffix': {'type': 'STRING'},
                'forbidden_anachronisms': {'type': 'STRING'},
                'recurring_asset_keys': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
            },
            'required': ['period_label', 'visual_style_suffix', 'forbidden_anachronisms', 'recurring_asset_keys'],
        },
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
                    'uncertain_claims': {'type': 'STRING'},
                    'transition_out': {'type': 'STRING'},
                },
                'required': ['act_name', 'scene_count', 'target_words', 'beat_goal', 'key_facts', 'uncertain_claims', 'transition_out'],
            },
        },
    },
    'required': [
        'title', 'alt_titles', 'thumbnail_headline', 'thumbnail_prompt', 'core_mystery',
        'arc_summary', 'description_intro', 'tags', 'hashtags', 'pinned_comment', 'era_style_bible', 'acts'
    ],
}

outline = payload.get('long_outline')
if not outline or not outline.get('acts'):
    print('Generating 5-Act 8-10 Min Documentary Master Outline + Era Style Bible...', flush=True)
    sys_out = (
        'You are the Executive Showrunner and Historical Researcher for "Beyond Known Fact", producing rigorous, '
        'cinematic 8-to-10-minute (1,200-1,500 words, 48-56 shots) 16:9 YouTube documentaries. '
        'CRITICAL ACCURACY RULE: Never invent sensational numbers or present historical hypotheses as proven facts. '
        'Clearly separate documented evidence from scholarly debate.'
    )
    prompt_out = (
        f"DOCUMENTARY IDEA:\nTitle/Topic: {idea.get('title') or custom_topic}\n"
        f"Hook: {idea.get('hook') or ''}\nPremise: {idea.get('premise') or custom_topic}\n"
        f"Thumbnail Direction: {idea.get('thumbnail_concept') or ''}\n{learning_mem}\n\n"
        f"DESIGN EXACTLY 5 ACTS TOTALING ~52 SHOTS AND ~1,350 SPOKEN WORDS (8.5 to 9.5 minutes):\n"
        f"- Act 1 — Cold Open (scene_count: 6, target_words: 155): Drop straight into the sensory scene/paradox at 0:00.\n"
        f"- Act 2 — Primary Witnesses & World (scene_count: 11, target_words: 295): Documented accounts, period context, ending in Re-Hook #1.\n"
        f"- Act 3 — The Deeper Pattern / Escalation (scene_count: 12, target_words: 320): Physical/historical turning point and unexpected complication.\n"
        f"- Act 4 — Forensic Evidence & Consequences (scene_count: 14, target_words: 365): Scientific/archival evidence, nuance, separating coincidence from causation.\n"
        f"- Act 5 — Reckoning & Lasting Echo (scene_count: 9, target_words: 215): Honest synthesis, avoiding clickbait exaggeration, haunting final image.\n\n"
        f"ALSO DEFINE era_style_bible:\n"
        f"- period_label: exact historical century/region\n"
        f"- visual_style_suffix: concise 18-30 word cinematic grading & period realism directive (no fantasy, no text)\n"
        f"- forbidden_anachronisms: comma-separated list of period-wrong buildings, costumes, weapons, or tropes to block\n"
        f"- recurring_asset_keys: 4 to 6 clean snake_case keys (e.g. 'ancient_map_overview', 'key_glacier_site') for intentional visual callbacks.\n"
        f"Provide title (45-62 chars, ZERO 'Part 1', NO exaggeration), 2 alt_titles, 2-4 word thumbnail_headline, text-free 16:9 thumbnail_prompt, 3-sentence SEO description_intro, 16-22 comma-ready tags (<460 chars), 4 hashtags, and 1 thoughtful pinned_comment."
    )
    outline = call_ai(sys_out, prompt_out, OUTLINE_SCHEMA, 0.70, 4096)

acts = outline.get('acts') or []
era_bible = outline.get('era_style_bible') or {}
era_period = str(era_bible.get('period_label') or 'Historical Documentary')
era_suffix = str(era_bible.get('visual_style_suffix') or 'naturalistic overcast lighting, muted desaturated earth and slate-blue tones, 35mm documentary realism')
era_forbidden = str(era_bible.get('forbidden_anachronisms') or 'modern objects, fantasy armor, Renaissance buildings in ancient scenes, text overlays')
recurring_keys = [str(k).strip() for k in (era_bible.get('recurring_asset_keys') or []) if str(k).strip()]

ACT_SHOTS_SCHEMA = {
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
                    'asset_key': {'type': 'STRING'},
                    'reuse_asset_key': {'type': 'STRING'},
                    'on_screen_headline': {'type': 'STRING'},
                    'stat_value': {'type': 'STRING'},
                    'camera_motion': {'type': 'STRING'},
                    'transition': {'type': 'STRING'},
                    'sfx_cue': {'type': 'STRING'},
                    'pause_after_ms': {'type': 'INTEGER'},
                },
                'required': [
                    'chapter_label', 'chapter_title', 'narration', 'visual_component', 'media_provider',
                    'media_query', 'visual_spec', 'asset_key', 'reuse_asset_key', 'on_screen_headline',
                    'stat_value', 'camera_motion', 'transition', 'sfx_cue', 'pause_after_ms'
                ]
            }
        }
    },
    'required': ['scenes']
}

all_scenes = []
known_asset_keys = []
prev_summary = ''

sys_act = (
    'You are an Emmy-caliber YouTube documentary screenwriter and Shot Planner (style: LEMMiNO, RealLifeLore, History Dose) '
    'for "Beyond Known Fact". Write gripping, natural spoken English — ZERO fluff, ZERO "in this video", ZERO AI cliches '
    '("delve", "tapestry", "testament", "realm", "shrouded in mystery").\n'
    'HISTORICAL ACCURACY: State documented facts clearly, and explicitly frame debated hypotheses using grounded language ("scholars debate", "one hypothesis suggests", "surviving accounts report").\n'
    'SHOT PACING: Split narration at natural story/sentence beats (18 to 32 spoken words per shot = ~7 to 12 seconds). Never split mid-phrase.\n'
    'VISUAL VARIETY: Never put two similar dark cityscapes or two identical framing concepts back-to-back. Alternate wide establishing shots, intimate human details, archival manuscripts/artifacts, maps/stats, and scientific imagery.\n'
    + MEDIA_ROUTING_RULES
)

for act_idx, act in enumerate(acts):
    act_num = act_idx + 1
    default_counts = [6, 11, 12, 14, 9]
    target_shots = int(act.get('scene_count') or (default_counts[act_idx] if act_idx < len(default_counts) else 10))
    target_shots = max(5, min(15, target_shots))
    target_words = int(act.get('target_words') or (target_shots * 26))
    per_min = max(16, int(target_words / max(1, target_shots)) - 6)
    per_max = max(per_min + 8, int(target_words / max(1, target_shots)) + 8)

    # Split large acts (>10 shots) into two balanced micro-batches so LLM output is rich, never truncated, and hits 45-60 shots cleanly
    sub_batches = [target_shots] if target_shots <= 9 else [target_shots // 2, target_shots - (target_shots // 2)]
    act_scenes_collected = []

    for b_idx, batch_shots in enumerate(sub_batches):
        batch_words = int(round(target_words * (batch_shots / float(target_shots))))
        is_act_start = (b_idx == 0)
        part_hint = (
            f"PART {b_idx + 1} of {len(sub_batches)} of this Act"
            if len(sub_batches) > 1
            else "FULL ACT"
        )
        avail_reuse_str = ', '.join(known_asset_keys[-12:]) if known_asset_keys else 'NONE YET'
        recent_specs = ' | '.join(str(s.get('visual_spec', ''))[:65] for s in all_scenes[-4:])

        prompt_act = (
            f"DOCUMENTARY TITLE: {outline.get('title', '')}\n"
            f"CORE MYSTERY: {outline.get('core_mystery', '')}\n"
            f"OVERALL ARC: {outline.get('arc_summary', '')}\n"
            f"ERA STYLE BIBLE ({era_period}):\n"
            f"- Visual Look: {era_suffix}\n"
            f"- STRICTLY FORBIDDEN ANACHRONISMS: {era_forbidden}\n"
            f"- Planned Recurring Keys: {', '.join(recurring_keys) or 'use descriptive snake_case'}\n"
            f"- Already Created asset_keys Available for Intentional Callback Reuse: {avail_reuse_str}\n"
            f"{learning_mem}\n\n"
            f"CURRENT ACT ({act_num}/{len(acts)} — {part_hint}): {act.get('act_name', f'Act {act_num}')}\n"
            f"- Beat Goal: {act.get('beat_goal', '')}\n"
            f"- Documented Facts to Include: {act.get('key_facts', '')}\n"
            f"- Uncertain / Debated Points (DO NOT state as proven fact!): {act.get('uncertain_claims', '')}\n"
            f"- Transition Out: {act.get('transition_out', '') if b_idx == len(sub_batches) - 1 else 'Build smoothly into the second half of this act.'}\n"
            f"- Previous Narration Context: {prev_summary or 'THIS IS THE COLD OPEN (0:00). Drop straight into the strongest concrete historical moment!'}\n"
            f"- Recent Visuals (DO NOT REPEAT): {recent_specs or 'None'}\n\n"
            f"DESIGN EXACTLY {batch_shots} STORY-DRIVEN SHOTS totaling ~{batch_words} spoken words ({per_min}-{per_max} words per shot):\n"
            f"1. {'First shot of Acts 2..5 MUST use visual_component=chapter_card with chapter_label=CHAPTER ' + str(act_num) + ' and short 3-5 word on_screen_headline.' if (is_act_start and act_num >= 2) else 'Use visual_component=cinematic on most shots, and selectively use stat_callout (for verified dates/numbers in stat_value) or quote_card (for real primary-source quotes).'}\n"
            f"2. Visual Mix: ~30% wikimedia_image (real ruins/artifacts/manuscripts/scientific photos with precise 2-4 word media_query), ~10% nasa_video (ONLY if space/Earth-from-orbit/atmosphere!) or stock_video, ~60% ai_image (period-accurate 16:9 historical reconstruction in visual_spec with ZERO text/letters).\n"
            f"3. Smart Reuse: Assign a clean snake_case asset_key (e.g. 'ravenna_street_536') to major original scenes. For intentional visual callbacks (at most 1-2 shots in this batch, NEVER back-to-back with the same asset), set reuse_asset_key to one of the Already Created asset_keys above with a DIFFERENT camera_motion; otherwise leave reuse_asset_key empty ''.\n"
            f"4. Vary camera_motion (push_in | pull_out | pan_left | pan_right | pan_up | snap_zoom) and transition (fade | cut | whip_pan | slide_up | zoom_punch). Never use the same camera_motion 3 times in a row.\n"
            f"5. sfx_cue: use 'silence' on ~60% of routine narration cuts so audio breathes naturally; use 'whoosh', 'bass drop', 'clock tick', or 'wind' ONLY on chapter starts, major reveals, and sharp transitions.\n"
            f"6. pause_after_ms: 140 to 420 (higher after chapter cards or dramatic beats)."
        )
        print(f'Shot-Planning Act {act_num}/{len(acts)} ({part_hint}, target={batch_shots} shots)...', flush=True)
        act_res = call_ai(sys_act, prompt_act, ACT_SHOTS_SCHEMA, 0.70, 6144)
        batch_list = act_res.get('scenes') or []
        for sc in batch_list:
            sc['act_index'] = act_num
            sc['act_name'] = act.get('act_name', f'Chapter {act_num}')
            ak = re.sub(r'[^a-z0-9_]+', '_', str(sc.get('asset_key') or '').lower()).strip('_')
            rk = re.sub(r'[^a-z0-9_]+', '_', str(sc.get('reuse_asset_key') or '').lower()).strip('_')
            sc['asset_key'] = ak
            sc['reuse_asset_key'] = rk if (rk and rk in known_asset_keys) else ''
            if ak and ak not in known_asset_keys and not sc['reuse_asset_key']:
                known_asset_keys.append(ak)
            act_scenes_collected.append(sc)
            all_scenes.append(sc)
        prev_summary = ' '.join(str(s.get('narration', '')) for s in batch_list[-3:])[:360]
        time.sleep(1.2)

    print(f'Act {act_num}/{len(acts)} complete: {len(act_scenes_collected)} shots planned', flush=True)

for idx, sc in enumerate(all_scenes):
    sc['scene_index'] = idx + 1

expanded = {
    'schema_version': '2.0',
    'target_format': 'long',
    'title': outline.get('title') or 'Beyond Known Documentary',
    'alt_titles': outline.get('alt_titles') or [],
    'thumbnail_headline': outline.get('thumbnail_headline') or '',
    'thumbnail_prompt': outline.get('thumbnail_prompt') or '',
    'opening_hook': (all_scenes[0].get('narration', '') if all_scenes else '')[:180],
    'description_intro': outline.get('description_intro') or '',
    'tags': outline.get('tags') or [],
    'hashtags': outline.get('hashtags') or ['#History', '#Mystery', '#Documentary', '#BeyondKnown'],
    'pinned_comment': outline.get('pinned_comment') or '',
    'era_style_bible': era_bible,
    'scenes': all_scenes,
}
json.dump(expanded, open('expanded_blueprint.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
tot_words = sum(len(str(s.get('narration', '')).split()) for s in all_scenes)
print(f'Long-Form Shot Plan ready: {len(all_scenes)} shots, {tot_words} words, {len(known_asset_keys)} unique asset_keys!', flush=True)