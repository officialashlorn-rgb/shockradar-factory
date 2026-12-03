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
CRITICAL FLUX PROMPT RULE FOR visual_spec: Describe ONLY pure physical scenes, people, landscapes, architecture, or objects in naturalistic lighting. NEVER ask AI to draw maps with place names, written inscriptions, documents with letters, charts, or signs (use wikimedia_image for real maps/manuscripts instead!). NEVER write the words "zero text", "no text", or "no letters" inside visual_spec (image models misread those words and print "0 TEXT" on screen!)."""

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
        'You are a master YouTube Shorts viral storyteller for "Beyond Known Fact" (style: fast-paced, credible, high-retention historical & Earth-science micro-documentary).\n'
        'STRICT VIRAL STORYTELLING & PACING RULES:\n'
        '- 100% STANDALONE (ZERO "Part 1", ZERO "Watch full video", ZERO "Subscribe for part 2").\n'
        '- FAST VISUAL PACING: Write EXACTLY 10 tight visual beats (scenes), 7 to 11 spoken words per scene, 75 to 96 spoken words TOTAL (~32-38 seconds = crisp ~3.3s per visual cut so viewers NEVER swipe away from static images!).\n'
        '- SCENE 1 = BELIEF-REVERSAL HOOK: Immediately flip what the viewer assumes to be true in the VERY FIRST sentence AND explicitly name the concrete recognizable subject (exact sea, fortress, empire, creature, or event)!\n'
        '- NATURAL CLAUSE BOUNDARIES: Each scene narration MUST be a complete short sentence or clean natural clause boundary. NEVER break mid-noun-phrase.\n'
        '- COMPLETE, SATISFYING PAYOFF ENDING (NO BROKEN CUT-OFF LOOPS!): Scenes 9 and 10 MUST genuinely answer the hook with the real historical/scientific resolution and end on a punchy, COMPLETE closing sentence ending with a period. STRICTLY FORBIDDEN to end on a dangling cut-off phrase like "because of", "which is why", or any unfinished preposition!\n'
        '- PERFECT SPELLING & LITERAL VISUAL MATCH: Double-check exact spelling of all proper names and places (e.g., "Alborz", "Nizari Ismailis", "Hassan-i Sabbah", "Antikythera"). Match visual_spec LITERALLY to every concrete noun & setting spoken in THAT exact scene (if narration says "guards outside a military tent at night", show a dimly lit war camp with tents and guards at night — NEVER an empty castle hallway!).\n'
        '- NO GENERIC TOP BANNERS: NEVER put redundant hype labels like "Master Tactician", "Total Victory", or "Unconquerable Fortress" in on_screen_headline! Leave on_screen_headline empty "" on at least 8 of 10 scenes; ONLY use it on Scene 1 for crisp real context (e.g. "Alamut, Persia · 1090 AD") or on 1 stat_callout.\n'
        '- MOBILE-SAFE TITLE: title MUST be strictly 28 to 50 characters, punchy and high-CTR (e.g., "How One Dagger Stopped an Entire Army"), NEVER a 65-char essay!\n'
        '- ZERO AI cliches ("delve into", "tapestry", "in today\'s world").\n'
        + MEDIA_ROUTING_RULES
    )
    prompt_short = (
        f"SELECTED STANDALONE SHORT IDEA:\n"
        f"Title/Topic: {idea.get('title') or custom_topic}\n"
        f"Opening Hook Direction: {idea.get('hook') or ''}\n"
        f"Premise: {idea.get('premise') or custom_topic}\n"
        f"{learning_mem}\n\n"
        f"WRITE EXACTLY 10 FAST-PACED VISUAL SCENES (7 to 11 spoken words per scene, 75-96 words total = ~3.3s per cut):\n"
        f"1. title: STRICTLY <= 50 characters, punchy & mobile-safe (complemented by 2-4 word curiosity-gap thumbnail_headline that does NOT repeat the title).\n"
        f"2. Scene 1 MUST use the belief-reversal hook technique AND name the exact recognizable subject. Put ONLY a real location/era context in Scene 1 on_screen_headline (e.g., 'Persia · 1090 AD') and leave on_screen_headline empty '' on almost every other scene!\n"
        f"3. Scenes 2-8 escalate the concrete evidence and visual story with a fresh camera angle or subject on EVERY single cut (NEVER repeat the same setting twice in a row).\n"
        f"4. Scenes 9-10 deliver the full answer/payoff and end with a COMPLETE, memorable closing sentence ending with a period (ZERO dangling fragments).\n"
        f"5. Choose media_provider intelligently per scene ('nasa_video' ONLY if space/planet/asteroid, 'wikimedia_image' ONLY if real landmark/fossil/artifact, 'stock_video' for atmospheric nature B-roll, 'ai_image' for period-accurate reconstructions).\n"
        f"6. Use visual_component='cinematic' on 9 scenes, and at most ONE 'stat_callout' with 100% consistent units.\n"
        f"7. pause_after_ms: 40 to 100 on routine cuts so narration flows seamlessly across cuts (0 on Scene 10).\n"
        f"8. tags: 14-18 clean SEO keywords (no # symbols, total under 430 chars). hashtags: 4 tags including #Shorts and #BeyondKnownFact."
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
        title_len = len(str(cand.get('title') or '').strip())
        if len(sc_list) >= 8 and 62 <= wc_try <= 115 and not dangling_end and title_len <= 56:
            break
        fix_reasons = []
        if len(sc_list) < 8:
            fix_reasons.append(f"Only {len(sc_list)} scenes generated; MUST write 9 to 10 tight scenes (~3.3s each) so visuals stay dynamic!")
        if wc_try < 62 or wc_try > 115:
            fix_reasons.append(f"Word count was {wc_try} words (MUST be 75 to 96 words across 10 scenes, 7-11 words per scene).")
        if title_len > 56:
            fix_reasons.append(f"Title was {title_len} chars (too long for mobile!); shorten title to <= 50 chars.")
        if dangling_end:
            fix_reasons.append(f'Final scene ended on an unfinished dangling phrase ("{last_nar[-55:]}"). Rewrite final scene as a COMPLETE, satisfying closing sentence ending with a period!')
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
        f"- visual_style_suffix: concise 18-26 word positive photography lighting & color-grading directive (describe ONLY real lens, light, and muted tones — NEVER include negative words like 'no text' or 'zero text')\n"
        f"- forbidden_anachronisms: comma-separated list of period-wrong buildings, costumes, weapons, or tropes to block\n"
        f"- recurring_asset_keys: 4 to 6 clean snake_case keys (e.g. 'ancient_map_overview', 'key_glacier_site') for intentional visual callbacks.\n"
        f"Provide title (STRICTLY 36-54 chars so it never truncates on mobile, ZERO 'Part 1', NO exaggeration), 2 alt_titles, 2-4 word curiosity-gap thumbnail_headline (do NOT just repeat the title!), realistic historical documentary 16:9 thumbnail_prompt (authentic aged materials, natural lighting, NO neon sci-fi glow and NEVER write 'no text' in the prompt), 3-sentence SEO description_intro, 16-22 comma-ready tags (<460 chars), 4 hashtags, and 1 thoughtful pinned_comment."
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
doc_covered_points = []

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
        if len(sub_batches) > 1:
            part_scope_rule = (
                "FIRST HALF ONLY: Cover ONLY the opening half of this Act's setup and initial facts. Leave the deeper twist, second half of evidence, and closing transition for PART 2!"
                if b_idx == 0
                else "SECOND HALF ONLY (STRICT ANTI-REPETITION!): PART 1 ALREADY INTRODUCED THIS ACT! DO NOT re-introduce the Act, DO NOT re-state any date, person, discovery, or fact already narrated in PART 1 below! Continue IMMEDIATELY from the final sentence of PART 1 into brand-new evidence, deeper implications, and the Act's closing transition."
            )
        else:
            part_scope_rule = "Cover this Act cleanly from start to finish without repeating facts from previous Acts."

        act_so_far_lines = [f"- S{k+1}: {str(s.get('narration', '')).strip()}" for k, s in enumerate(act_scenes_collected)]
        act_so_far_block = "\n".join(act_so_far_lines)[-1300:] if act_so_far_lines else "None yet (start of Act)."
        prior_acts_brief = " | ".join(doc_covered_points[-10:])[-600:] if doc_covered_points else "None yet."
        avail_reuse_str = ', '.join(known_asset_keys[-10:]) if known_asset_keys else 'NONE YET'
        recent_specs = ' | '.join(str(s.get('visual_spec', ''))[:65] for s in all_scenes[-4:])

        prompt_act = (
            f"DOCUMENTARY TITLE: {outline.get('title', '')}\n"
            f"CORE MYSTERY: {outline.get('core_mystery', '')}\n"
            f"OVERALL ARC: {outline.get('arc_summary', '')}\n"
            f"ERA STYLE BIBLE ({era_period}):\n"
            f"- Visual Look: {era_suffix}\n"
            f"- STRICTLY FORBIDDEN ANACHRONISMS: {era_forbidden}\n"
            f"- Already Created asset_keys Available for Rare Callback Reuse: {avail_reuse_str}\n"
            f"{learning_mem}\n\n"
            f"CURRENT ACT ({act_num}/{len(acts)} — {part_hint}): {act.get('act_name', f'Act {act_num}')}\n"
            f"- PART SCOPE RULE: {part_scope_rule}\n"
            f"- Beat Goal: {act.get('beat_goal', '')}\n"
            f"- Documented Facts Pool for this Act: {act.get('key_facts', '')}\n"
            f"- Uncertain / Debated Points (DO NOT state as proven fact!): {act.get('uncertain_claims', '')}\n"
            f"- Transition Out: {act.get('transition_out', '') if b_idx == len(sub_batches) - 1 else 'End mid-momentum so PART 2 continues seamlessly without restarting.'}\n"
            f"- ALREADY NARRATED IN EARLIER ACTS (DO NOT REPEAT): {prior_acts_brief}\n"
            f"- ALREADY NARRATED IN PART 1 OF THIS ACT (STRICTLY FORBIDDEN TO REPEAT!):\n{act_so_far_block}\n"
            f"- Last Sentence Spoken Before This Batch: {prev_summary or 'COLD OPEN (0:00). Drop straight into the strongest concrete historical moment!'}\n"
            f"- Recent Visuals (DO NOT REPEAT): {recent_specs or 'None'}\n\n"
            f"DESIGN EXACTLY {batch_shots} STORY-DRIVEN SHOTS totaling ~{batch_words} spoken words ({per_min}-{per_max} words per shot):\n"
            f"1. {'First shot of Acts 2..5 MUST use visual_component=chapter_card with chapter_label=CHAPTER ' + str(act_num) + ' and short 3-5 word on_screen_headline.' if (is_act_start and act_num >= 2) else 'Use visual_component=cinematic on most shots, and selectively use stat_callout (verified numbers in stat_value) or quote_card (real primary-source quotes). NEVER use chapter_card in PART 2!'}\n"
            f"2. Visual Mix: ~30% wikimedia_image (real ruins/artifacts/manuscripts/maps/scientific photos with precise 2-4 word media_query), ~10% nasa_video (ONLY if space/Earth-from-orbit/atmosphere!) or stock_video, ~60% ai_image (pure physical 16:9 historical photography — NEVER ask AI to draw maps with labels, text, inscriptions, or modern labs/x-ray skulls, and NEVER write 'no text' or 'zero text' inside visual_spec!).\n"
            f"3. Smart Reuse: Assign a clean snake_case asset_key to major original scenes. Keep reuse_asset_key empty '' on at least 85% of shots (use AT MOST 1 intentional callback in this batch, NEVER back-to-back).\n"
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
        prev_summary = ' '.join(str(s.get('narration', '')) for s in batch_list[-2:])[:320]
        if batch_list:
            doc_covered_points.append(f"A{act_num}P{b_idx+1}: " + str(batch_list[0].get('narration', ''))[:85] + " ... " + str(batch_list[-1].get('narration', ''))[:85])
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