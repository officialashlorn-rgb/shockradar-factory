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
custom_mode = str(payload.get('custom_mode') or 'idea').strip()  # 'idea' | 'polish_story'
raw_story = str(payload.get('raw_story') or '').strip()
series_ctx = payload.get('series_context') if isinstance(payload.get('series_context'), dict) else None

# Backward compatibility: if a complete pre-built blueprint is explicitly provided, pass straight to validation
provided_bp = payload.get('blueprint')
if isinstance(provided_bp, dict) and isinstance(provided_bp.get('scenes'), list) and len(provided_bp['scenes']) >= (4 if not is_long else 10):
    json.dump(provided_bp, open('expanded_blueprint.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    full_txt = "\n\n".join(str(s.get('narration', '')).strip() for s in provided_bp['scenes'] if str(s.get('narration', '')).strip())
    open('master_script.txt', 'w', encoding='utf-8').write(f"# {provided_bp.get('title', 'Beyond Known')}\n\n{full_txt}\n")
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
                    'temperature': temp if retry == 0 else max(0.30, temp - 0.18),
                    'max_tokens': max_tokens,
                },
                timeout=90,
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
- "nasa_video": ONLY for real outer space, planets, Earth from orbit, asteroids, solar flares, moon, rockets, black holes, or upper atmosphere! STRICTLY FORBIDDEN for ground-level history, ecosystems, humans, animals, castles, or cities!
- "met_museum_image": For genuine historical artifacts, textiles, coins, armor, scrolls, pottery, paintings, or ancient art from The Metropolitan Museum of Art (CC0 Public Domain). Use a clean 2-4 word museum query in media_query (e.g., "Byzantine gold solidus", "Chinese silk textile", "Persian ceramic bowl").
- "wikimedia_image": For real-world landmarks, landscapes, satellite/scientific photography, historical manuscripts, maps, or museum sites. Use a precise 2-4 word encyclopedic search term in media_query.
- "stock_video": For atmospheric real-world B-roll video (e.g., "rainforest mist aerial", "desert dust storm", "ocean waves night").
- "ai_image": For period-accurate reconstructions, human storytelling scenes, scientific visualizations, or dramatic close-ups requiring exact framing.
CRITICAL FLUX PROMPT RULE FOR visual_spec: Describe ONLY pure physical scenes, people, landscapes, architecture, or objects in naturalistic lighting matching the exact period and subject. NEVER ask AI to draw maps with place names, written signs, modern cameras/tools, or text. NEVER write the words "zero text", "no text", or "no letters" inside visual_spec (Flux misreads those words and prints "0 TEXT" on screen!)."""

THUMBNAIL_RULES = """THUMBNAIL QUALITY RULES:
- Communicate ONE central curiosity gap that complements the title (NEVER repeat the title verbatim).
- thumbnail_headline: STRICTLY 2 to 4 natural, punchy English words (e.g., "THE SILK HEIST", "DESERT FEEDS JUNGLE" — NEVER stiff/clunky AI phrasing!).
- thumbnail_prompt: ONE unmistakable visual focal point readable on a tiny phone screen, strong contrast, authentic physical textures and natural dramatic lighting (NO neon sci-fi glow, NO generic clutter, never claim an uncertain reconstruction is a verified artifact, NEVER write "no text" or "zero text")."""

# =========================================================
# PATH A: STANDALONE VIRAL SHORT (9:16) — SCRIPT-FIRST & SAVE-FIRST -> 9-10 FAST CUTS!
# =========================================================
if not is_long:
    SHORT_MASTER_SCHEMA = {
        'type': 'OBJECT',
        'properties': {
            'hook_candidates': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
            'selected_hook': {'type': 'STRING'},
            'hook_visual_00s': {'type': 'STRING'},
            'master_narration': {'type': 'STRING'},
            'historical_period': {'type': 'STRING'},
            'visual_context': {'type': 'STRING'},
            'forbidden_elements': {'type': 'STRING'},
            'scene1_context_tag': {'type': 'STRING'},
            'title': {'type': 'STRING'},
            'alt_titles': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
            'thumbnail_headline': {'type': 'STRING'},
            'thumbnail_prompt': {'type': 'STRING'},
            'description_intro': {'type': 'STRING'},
            'tags': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
            'hashtags': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
            'pinned_comment': {'type': 'STRING'},
        },
        'required': [
            'hook_candidates', 'selected_hook', 'hook_visual_00s', 'master_narration',
            'historical_period', 'visual_context', 'forbidden_elements', 'scene1_context_tag',
            'title', 'alt_titles', 'thumbnail_headline', 'thumbnail_prompt',
            'description_intro', 'tags', 'hashtags', 'pinned_comment'
        ],
    }

    SHORT_SEG_SCHEMA = {
        'type': 'OBJECT',
        'properties': {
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
        'required': ['scenes'],
    }

    is_polish_short = (custom_mode == 'polish_story' and len(raw_story) >= 40)
    sys_sm = (
        'You are a world-class YouTube Shorts viral storyteller for "Beyond Known Fact" (9:16 micro-documentaries).\n'
        'STEP 1 — DRAFT 3 AGGRESSIVE SCROLL-STOPPING HOOKS in hook_candidates (10-14 words each):\n'
        '- Candidate 1: Immediate physical threat, sensory shock, or life-or-death stakes.\n'
        '- Candidate 2: Impossible real-world paradox.\n'
        '- Candidate 3: Brutal belief-reversal that flips a common assumption.\n'
        'STRICT HOOK LAWS:\n'
        '- NEVER start the first 3 seconds with an obscure proper noun, unfamiliar historical name, or textbook date!\n'
        '- Put the sharpest candidate into selected_hook, and describe the EXACT 00:00 physical close-up visual in hook_visual_00s (so what the title promises appears IMMEDIATELY at 0:00!).\n'
        'STEP 2 — WRITE ONE COMPLETE, COHESIVE master_narration (78 to 96 words TOTAL = ~32-38s):\n'
        '- Start verbatim with selected_hook.\n'
        '- Connect beats with BUT / THEREFORE causality (never flat encyclopedia lists).\n'
        '- Deliver a COMPLETE, deeply satisfying payoff ending cleanly with a period (ZERO dangling cut-off phrases like "because of" or "which is why"!).\n'
        '- 100% STANDALONE (ZERO "Part 1", ZERO "Watch full video", ZERO AI cliches like "delve", "tapestry", "testament").\n'
        '- title: STRICTLY 26-50 chars (mobile-safe!), may include AT MOST 1 relevant topic emoji at the end.\n'
        '- description_intro: 2 vivid sentences with 1-2 restrained topic-relevant emojis.\n'
        '- pinned_comment: 1 engaging question with 1 natural emoji.\n'
        + THUMBNAIL_RULES
    )

    if is_polish_short:
        prompt_sm = (
            f"USER PROVIDED FULL STORY TO POLISH FOR A 9:16 YOUTUBE SHORT (PRESERVE EXACT PLOT & FACTS — DO NOT INVENT A DIFFERENT TOPIC!):\n"
            f"\"\"\"{raw_story[:3500]}\"\"\"\n\n"
            f"Translate/polish this exact story into punchy, natural spoken English (78-96 words in master_narration). "
            f"Sharpen the opening line into a scroll-stopping hook without changing the user's core story, preserve all real facts faithfully, and end cleanly with a complete closing sentence."
        )
    else:
        prompt_sm = (
            f"SELECTED SHORT IDEA:\n"
            f"Topic/Title Direction: {idea.get('title') or custom_topic}\n"
            f"Initial Hook Direction: {idea.get('hook') or ''}\n"
            f"Premise: {idea.get('premise') or custom_topic}\n"
            f"{learning_mem}\n\n"
            f"Write the complete 78-96 word master_narration (with 3 aggressive hook_candidates -> pick sharpest selected_hook + exact 00:00 hook_visual_00s), "
            f"period/setting rules (historical_period, visual_context, forbidden_elements), crisp 2-4 word scene1_context_tag (e.g. 'Amazon Basin' or 'Persia · 1090 AD'), "
            f"mobile-safe title (<=50 chars), 2 alt_titles, high-CTR thumbnail_headline & thumbnail_prompt, description_intro, 14-18 tags (<430 chars, no #), 4 hashtags (#Shorts #BeyondKnownFact + 2), and pinned_comment."
        )

    print('[Short Step 1/2] Writing & Polishing Complete Master Script FIRST...', flush=True)
    best_sm = None
    best_wc = -1
    cur_p = prompt_sm
    for try_i in range(3):
        cand = call_ai(sys_sm, cur_p, SHORT_MASTER_SCHEMA, 0.78 if try_i == 0 else 0.55, 3000)
        mn = ' '.join(str(cand.get('master_narration') or '').split()).strip()
        wc_m = len(mn.split())
        dangling = bool(re.search(r'(?:\b(?:because of|because|which is why|and that is why|so that|leading to|due to|until|when|where|with|from|into|of|to|for|and|but|or|that)|[,;:\-\u2014])$', mn.lower()))
        tlen = len(str(cand.get('title') or '').strip())
        print(f'Short master script try {try_i+1}: {wc_m} words, title={tlen}c, dangling={dangling}', flush=True)
        if wc_m > best_wc:
            best_wc = wc_m
            best_sm = cand
        if 66 <= wc_m <= 110 and not dangling and tlen <= 56:
            break
        fixes = []
        if wc_m < 66 or wc_m > 110:
            fixes.append(f'Word count was {wc_m}; MUST be 78 to 96 words.')
        if dangling:
            fixes.append('Script ended on a dangling phrase; end with a COMPLETE closing sentence ending with a period!')
        if tlen > 56:
            fixes.append(f'Title was {tlen} chars; shorten to <= 50 chars!')
        cur_p = prompt_sm + "\n\nCRITICAL FIX: " + " ".join(fixes)
        time.sleep(1.2)

    sm = best_sm or {}
    # SAVE COMPLETE MASTER SCRIPT IMMEDIATELY BEFORE SHOT BREAKDOWN OR ASSET GENERATION!
    json.dump(sm, open('master_script.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    open('master_script.txt', 'w', encoding='utf-8').write(
        f"# {sm.get('title', 'Beyond Known Short')}\n"
        f"# Selected Hook: {sm.get('selected_hook', '')}\n"
        f"# 00:00 Visual: {sm.get('hook_visual_00s', '')}\n\n"
        f"{sm.get('master_narration', '')}\n"
    )
    print('[Short Step 1/2] SAVED master_script.json & master_script.txt!', flush=True)

    # STEP 2: Segment saved master_narration cleanly into 9-10 fast visual cuts (~3.3s/cut)
    sys_sseg = (
        'You are a viral YouTube Shorts Visual Director. Split the EXACT saved master_narration into 9 to 10 fast, dynamic visual beats (~3.3s each, 7-11 words per cut).\n'
        'STRICT SEGMENTATION LAWS:\n'
        '- PRESERVE EVERY WORD of master_narration in exact order without adding filler or repeating sentences! Split ONLY at natural clause or sentence boundaries.\n'
        '- SCENE 1 (00:00) MUST depict hook_visual_00s directly (the exact concrete shock promised by the title!).\n'
        '- LITERAL VISUAL MATCH on EVERY cut: match visual_spec strictly to the exact nouns/setting spoken in THAT cut and the period/context rules.\n'
        '- NO GENERIC HYPE TOP BANNERS: Leave on_screen_headline empty "" on at least 8 of 10 cuts! ONLY put scene1_context_tag on Scene 1 (and optionally 1 verified stat_callout).\n'
        '- Vary camera_motion and keep pause_after_ms between 40 and 95 (0 on final scene).\n'
        + MEDIA_ROUTING_RULES
    )
    prompt_sseg = (
        f"TITLE: {sm.get('title', '')}\n"
        f"PERIOD/CONTEXT: {sm.get('historical_period', '')} | {sm.get('visual_context', '')}\n"
        f"FORBIDDEN ELEMENTS: {sm.get('forbidden_elements', '')}\n"
        f"SCENE 1 REQUIRED 00:00 VISUAL: {sm.get('hook_visual_00s', '')}\n"
        f"SCENE 1 CONTEXT TAG: {sm.get('scene1_context_tag', '')}\n\n"
        f"SAVED MASTER NARRATION (SPLIT FAITHFULLY INTO 9-10 VISUAL CUTS):\n{sm.get('master_narration', '')}"
    )
    print('[Short Step 2/2] Segmenting saved master script into 9-10 fast visual cuts...', flush=True)
    seg_res = call_ai(sys_sseg, prompt_sseg, SHORT_SEG_SCHEMA, 0.55, 4096)
    sc_out = seg_res.get('scenes') or []
    for i, sc in enumerate(sc_out):
        sc['scene_index'] = i + 1
        sc['historical_period'] = sm.get('historical_period', '')
        sc['visual_context'] = sm.get('visual_context', '')
        sc['forbidden_elements'] = sm.get('forbidden_elements', '')
        sc.setdefault('asset_key', '')
        sc.setdefault('reuse_asset_key', '')

    bp_short = {
        'schema_version': '2.0',
        'target_format': 'short',
        'title': sm.get('title') or 'Beyond Known Short',
        'alt_titles': sm.get('alt_titles') or [],
        'thumbnail_headline': sm.get('thumbnail_headline') or '',
        'thumbnail_prompt': sm.get('thumbnail_prompt') or '',
        'opening_hook': sm.get('selected_hook') or '',
        'description_intro': sm.get('description_intro') or '',
        'tags': sm.get('tags') or [],
        'hashtags': sm.get('hashtags') or ['#Shorts', '#BeyondKnownFact'],
        'pinned_comment': sm.get('pinned_comment') or '',
        'era_style_bible': {
            'period_label': sm.get('historical_period') or '',
            'visual_style_suffix': sm.get('visual_context') or 'naturalistic high-contrast documentary photography, 35mm lens',
            'forbidden_anachronisms': sm.get('forbidden_elements') or '',
        },
        'scenes': sc_out,
    }
    json.dump(bp_short, open('expanded_blueprint.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    wc_f = sum(len(str(s.get('narration', '')).split()) for s in sc_out)
    print(f'Short blueprint ready from saved Master Script: {len(sc_out)} fast cuts, {wc_f} words!', flush=True)
    raise SystemExit(0)

# =========================================================
# PATH B: 16:9 STORY-FIRST MINI-DOCUMENTARY — SCRIPT-FIRST & SAVE-FIRST -> CLEAN SENTENCE-BOUNDARY SHOTS!
# =========================================================
LONG_MASTER_SCHEMA = {
    'type': 'OBJECT',
    'properties': {
        'title': {'type': 'STRING'},
        'alt_titles': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'thumbnail_headline': {'type': 'STRING'},
        'thumbnail_prompt': {'type': 'STRING'},
        'hook_candidates': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'selected_hook': {'type': 'STRING'},
        'hook_visual_00s': {'type': 'STRING'},
        'story_architecture': {
            'type': 'OBJECT',
            'properties': {
                'cold_open_moment': {'type': 'STRING'},
                'central_question': {'type': 'STRING'},
                'human_stakes': {'type': 'STRING'},
                'causal_spine': {'type': 'STRING'},
                'final_payoff': {'type': 'STRING'},
            },
            'required': ['cold_open_moment', 'central_question', 'human_stakes', 'causal_spine', 'final_payoff'],
        },
        'era_style_bible': {
            'type': 'OBJECT',
            'properties': {
                'period_label': {'type': 'STRING'},
                'visual_context': {'type': 'STRING'},
                'visual_style_suffix': {'type': 'STRING'},
                'forbidden_anachronisms': {'type': 'STRING'},
                'recurring_asset_keys': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
            },
            'required': ['period_label', 'visual_context', 'visual_style_suffix', 'forbidden_anachronisms', 'recurring_asset_keys'],
        },
        'acts_scripts': {
            'type': 'ARRAY',
            'items': {
                'type': 'OBJECT',
                'properties': {
                    'act_number': {'type': 'INTEGER'},
                    'act_name': {'type': 'STRING'},
                    'chapter_headline': {'type': 'STRING'},
                    'dramatic_turn': {'type': 'STRING'},
                    'full_narration': {'type': 'STRING'},
                },
                'required': ['act_number', 'act_name', 'chapter_headline', 'dramatic_turn', 'full_narration'],
            },
        },
        'description_intro': {'type': 'STRING'},
        'tags': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'hashtags': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'pinned_comment': {'type': 'STRING'},
    },
    'required': [
        'title', 'alt_titles', 'thumbnail_headline', 'thumbnail_prompt',
        'hook_candidates', 'selected_hook', 'hook_visual_00s', 'story_architecture',
        'era_style_bible', 'acts_scripts', 'description_intro', 'tags', 'hashtags', 'pinned_comment'
    ],
}

ACT_SEGMENT_SCHEMA = {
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

is_polish_long = (custom_mode == 'polish_story' and len(raw_story) >= 80)

series_block = ""
if series_ctx:
    forbidden_ov = "\n".join(f"- DO NOT REPEAT: {x}" for x in (series_ctx.get('other_episodes_forbidden_overlap') or []))
    tease_next = str(series_ctx.get('next_episode_tease') or '').strip()
    series_block = (
        f"\n3-PART INDEPENDENT MINI-SERIES CONTEXT (Episode {series_ctx.get('episode_number')} of 3 — Theme: {series_ctx.get('series_theme')}):\n"
        f"- THIS EPISODE'S EXCLUSIVE ANGLE: {series_ctx.get('angle_label', '')} | Focus: {series_ctx.get('exclusive_facts_focus', '')}\n"
        f"- STRICT SERIES LEDGER (COVERED IN OTHER EPISODES — NEVER REPEAT!):\n{forbidden_ov}\n"
        f"- STANDALONE RULE: A viewer who has NOT seen the other episodes must learn a complete, self-contained story! NEVER put 'Part 1/2/3' in the title.\n"
        + (f"- SUBTLE END-SCREEN BRIDGE: In the final closing sentence, leave a natural curiosity spark pointing toward: \"{tease_next}\".\n" if tease_next else "")
    )

sys_master = (
    'You are an Emmy-caliber Documentary Showrunner & Master Storyteller (blending LEMMiNO, Fern, and HBO narrative craft) for "Beyond Known Fact".\n'
    'YOUR MISSION: Write ONE complete, unforgettable, cohesive Master Documentary Script FIRST (before any shot breakdown) so the viewer CANNOT look away.\n'
    'MASTER STORYTELLING LAWS:\n'
    '1. AGGRESSIVE HOOK WITHOUT SPOILING THE PAYOFF: Draft 3 scroll-stopping hook_candidates (<=15 words each). Pick the sharpest as selected_hook. NEVER start with an obscure proper noun or textbook date ("In 552 AD..."). Do NOT spoil the whole answer in the first 10 seconds — open a burning question!\n'
    '2. CONTENT-DRIVEN NATURAL RUNTIME (ZERO PADDING!): Let the genuine depth of the story dictate its exact length — typically 4.5 to 7 tight, electric minutes (~720 to 1,050 words total across 4 crisp Acts). NEVER stretch or pad to hit 8-10 minutes! Only go longer if there are genuinely distinct, non-repetitive twists.\n'
    '3. SHOW, DO NOT LECTURE: Use concrete sensory details, human stakes, and BUT / THEREFORE causal momentum. Mix vivid narrative sentences with short 4-to-7-word punchlines.\n'
    '4. ZERO REPETITION & ZERO ACADEMIC BOILERPLATE: NEVER repeat any fact or threat twice! STRICTLY FORBIDDEN to overuse robotic templates like "Scholars debate...", "Surviving historical accounts report...", "Historical records show...", or "One hypothesis suggests..." (express uncertainty naturally like a real filmmaker, NEVER mechanically!).\n'
    '5. FACTUAL RIGOR: Never invent fake percentages or fake statistics. Separate proven evidence from legend naturally.\n'
    '6. PACKAGING: title MUST be 32-52 chars (clean documentary authority, mobile-safe, ZERO "Part 1/2/3", 0 or at most 1 tasteful emoji ONLY if it truly fits). description_intro: 3 compelling sentences with 1-2 contextual emojis. pinned_comment: 1 sharp debate question with 1 emoji.\n'
    + THUMBNAIL_RULES
)

if is_polish_long:
    prompt_master = (
        f"USER PROVIDED FULL STORY TO POLISH INTO A 16:9 MINI-DOCUMENTARY (FAITHFULLY PRESERVE THE USER'S EXACT STORY, PLOT & FACTS!):\n"
        f"\"\"\"{raw_story[:6000]}\"\"\"\n\n"
        f"Translate/polish this exact story into cinematic, natural spoken English divided into 4 cohesive Acts in acts_scripts. "
        f"Do NOT change the user's plot or invent a different topic — only elevate spoken flow, sharpen the opening hook while honoring their story, build era_style_bible, and package metadata."
    )
else:
    prompt_master = (
        f"DOCUMENTARY SUBJECT:\n"
        f"Title Direction: {idea.get('title') or custom_topic}\n"
        f"Initial Hook Direction: {idea.get('hook') or ''}\n"
        f"Premise: {idea.get('premise') or custom_topic}\n"
        f"Thumbnail Direction: {idea.get('thumbnail_concept') or ''}\n"
        f"{series_block}{learning_mem}\n\n"
        f"WRITE THE COMPLETE, COHESIVE MASTER SCRIPT ACROSS 4 TIGHT ACTS (total ~740 to 1,040 words = ~5 to 7 minutes, ZERO repeated facts!):\n"
        f"- Act 1 (Cold Open, ~120-160w): Start verbatim with selected_hook + sensory scene + burning central question (do NOT reveal the final resolution yet!).\n"
        f"- Act 2 (The Stakes / Hidden World, ~190-270w): Ground real people, forces, and why the obvious path fails; end on a genuine twist.\n"
        f"- Act 3 (The Mechanism / Turning Point, ~220-310w): Unpack the bold move, hidden connection, or forensic breakthrough step-by-step with brand-new concrete details.\n"
        f"- Act 4 (The Payoff & Lasting Echo, ~170-250w): Deliver the resonant answer honestly and close on one unforgettable final image.\n\n"
        f"Also define era_style_bible (period_label, visual_context listing authentic clothes/architecture/objects, positive photography visual_style_suffix with ZERO 'no text' words, and strict forbidden_anachronisms)."
    )

print('[Long Step 1/2] Writing & Polishing Complete Master Script FIRST (before any shot/asset work)...', flush=True)
master_doc = call_ai(sys_master, prompt_master, LONG_MASTER_SCHEMA, 0.74, 7168)
acts_scripts = master_doc.get('acts_scripts') or []
if not acts_scripts:
    raise RuntimeError('MASTER_SCRIPT_EMPTY: acts_scripts missing!')

# SAVE COMPLETE MASTER SCRIPT IMMEDIATELY TO DISK BEFORE DOING ANYTHING ELSE!
json.dump(master_doc, open('master_script.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
script_lines = [
    f"# {master_doc.get('title', 'Beyond Known Documentary')}",
    f"# Selected Hook: {master_doc.get('selected_hook', '')}",
    f"# 00:00 Visual: {master_doc.get('hook_visual_00s', '')}",
    f"# Period: {(master_doc.get('era_style_bible') or {}).get('period_label', '')}",
    "",
]
total_master_words = 0
for a_i, asc in enumerate(acts_scripts):
    fnar = ' '.join(str(asc.get('full_narration') or '').split()).strip()
    total_master_words += len(fnar.split())
    script_lines.append(f"## ACT {a_i+1}: {asc.get('act_name', f'Act {a_i+1}')} ({asc.get('chapter_headline', '')})")
    script_lines.append(fnar)
    script_lines.append("")
open('master_script.txt', 'w', encoding='utf-8').write("\n".join(script_lines))
print(f'[Long Step 1/2] SAVED master_script.json & master_script.txt ({len(acts_scripts)} acts, {total_master_words} words)!', flush=True)

# =========================================================
# STEP 2: FAITHFUL SENTENCE-BOUNDARY SHOT SEGMENTATION OF SAVED MASTER SCRIPT
# =========================================================
era_bible = master_doc.get('era_style_bible') or {}
era_period = str(era_bible.get('period_label') or 'Documentary')
era_vis_ctx = str(era_bible.get('visual_context') or '')
era_suffix = str(era_bible.get('visual_style_suffix') or 'naturalistic documentary cinematography, muted realistic lighting, 35mm lens')
era_forbidden = str(era_bible.get('forbidden_anachronisms') or 'modern cameras, modern clothing, modern cargo ships, eyeglasses, baseball caps, fantasy glow')

sys_seg = (
    'You are an Emmy-caliber Documentary Visual Director & Editor for "Beyond Known Fact".\n'
    'YOUR TASK: Segment the ALREADY-WRITTEN Act script below into vivid, meaningful visual shots.\n'
    'STRICT SEGMENTATION & VISUAL LAWS:\n'
    '1. ZERO MID-PHRASE SLICING: EVERY shot narration MUST consist of 1 to 2 COMPLETE sentences ending in proper punctuation (. ! ?). STRICTLY FORBIDDEN to split one sentence into 5-word stuttering fragments!\n'
    '2. FAITHFUL TO SAVED SCRIPT: Preserve the Act script words faithfully in exact sequence — DO NOT rewrite, repeat, or pad!\n'
    '3. MEANINGFUL VISUAL SHIFTS: Aim for ~28 to 44 words per shot (~11-16s of smooth documentary camera motion), changing shot whenever the concept, location, or dramatic beat shifts.\n'
    '4. CHAPTER CARDS: Act 1 Shot 1 (00:00) MUST ALWAYS be visual_component="cinematic" (NEVER chapter_card at 00:00!). ONLY the FIRST shot of Act 2, Act 3, Act 4 (etc.) MUST have visual_component="chapter_card" with chapter_label="CHAPTER N" and chapter_title/on_screen_headline set to the short chapter headline.\n'
    '5. CLEAN CINEMATIC FRAME (ZERO POWERPOINT CLUTTER): On routine "cinematic" shots, leave on_screen_headline="" and stat_value="" EMPTY! Only add a brief 2-4 word place/year tag on at most 1 establishing shot per Act. ONLY use stat_callout for a REAL verified number EXPLICITLY SPOKEN in THAT exact shot narration (NEVER invent "100%" or counts!). ONLY use quote_card for a real quote >= 6 words with real attribution.\n'
    '6. PERIOD & SCALE ACCURACY: Every visual_spec MUST explicitly state the exact period, authentic clothing/materials, and accurate physical scale/count (e.g., if narration says two monks, show TWO robed monks; if tiny eggs, show tiny millimeter-scale specks!).\n'
    + MEDIA_ROUTING_RULES
)

all_scenes = []
known_asset_keys = []

for a_idx, asc in enumerate(acts_scripts):
    act_num = a_idx + 1
    act_name = str(asc.get('act_name') or f'Chapter {act_num}').strip()
    ch_head = str(asc.get('chapter_headline') or act_name).strip()
    act_text = ' '.join(str(asc.get('full_narration') or '').split()).strip()
    act_wc = max(20, len(act_text.split()))
    ideal_shots = max(4, min(7, int(round(act_wc / 36.0))))
    avail_reuse = ', '.join(known_asset_keys[-8:]) if known_asset_keys else 'NONE YET'
    recent_specs = ' | '.join(str(s.get('visual_spec', ''))[:60] for s in all_scenes[-3:])

    prompt_seg = (
        f"DOCUMENTARY TITLE: {master_doc.get('title', '')}\n"
        f"PERIOD: {era_period}\n"
        f"ALLOWED VISUAL CONTEXT: {era_vis_ctx}\n"
        f"STRICTLY FORBIDDEN ELEMENTS: {era_forbidden}\n"
        f"ACT {act_num}/{len(acts_scripts)}: {act_name} | CHAPTER HEADLINE: {ch_head}\n"
        f"{'SHOT 1 (00:00) REQUIRED VISUAL: ' + str(master_doc.get('hook_visual_00s') or '') if act_num == 1 else 'SHOT 1 MUST BE visual_component=chapter_card, chapter_label=CHAPTER ' + str(act_num) + ', on_screen_headline=' + ch_head}\n"
        f"ALREADY CREATED asset_keys FOR RARE CALLBACK (<=1 per Act, NEVER back-to-back): {avail_reuse}\n"
        f"RECENT VISUALS (DO NOT REPEAT): {recent_specs or 'None'}\n\n"
        f"SAVED ACT {act_num} NARRATION (~{act_wc} words -> split cleanly into ~{ideal_shots} complete-sentence shots):\n"
        f"\"\"\"{act_text}\"\"\"\n\n"
        f"Visual Mix: ~40-50% real verified media (met_museum_image for artifacts/art/coins/textiles OR wikimedia_image for real sites/ruins/nature/science/maps OR stock_video/nasa_video where relevant), ~40-50% ai_image (pure physical period-accurate photography, ZERO 'no text' words!), plus 1 tasteful non-adjacent callback via reuse_asset_key when appropriate.\n"
        f"Vary camera_motion (push_in|pull_out|pan_left|pan_right|pan_up|snap_zoom) and transition (fade|cut|whip_pan|slide_up|zoom_punch). Use sfx_cue='silence' on ~60% of routine cuts."
    )
    print(f'[Long Step 2/2] Segmenting saved Act {act_num}/{len(acts_scripts)} ({act_wc}w -> ~{ideal_shots} shots)...', flush=True)
    seg_res = call_ai(sys_seg, prompt_seg, ACT_SEGMENT_SCHEMA, 0.55, 6144)
    act_shots = seg_res.get('scenes') or []

    # Deterministic safety guarantee: Act 1 Shot 1 (00:00) is NEVER a chapter card; Act 2..N ALWAYS start with Chapter Card!
    if act_num == 1 and act_shots:
        act_shots[0]['visual_component'] = 'cinematic'
        act_shots[0]['chapter_label'] = ''
        act_shots[0]['chapter_title'] = ''
    elif act_num >= 2 and act_shots:
        act_shots[0]['visual_component'] = 'chapter_card'
        act_shots[0]['chapter_label'] = f'CHAPTER {act_num}'
        act_shots[0]['chapter_title'] = ch_head[:44]
        if not str(act_shots[0].get('on_screen_headline') or '').strip():
            act_shots[0]['on_screen_headline'] = ch_head[:44]

    for sc in act_shots:
        sc['act_index'] = act_num
        sc['act_name'] = act_name
        sc['historical_period'] = era_period
        sc['visual_context'] = era_vis_ctx
        sc['forbidden_elements'] = era_forbidden
        ak = re.sub(r'[^a-z0-9_]+', '_', str(sc.get('asset_key') or '').lower()).strip('_')
        rk = re.sub(r'[^a-z0-9_]+', '_', str(sc.get('reuse_asset_key') or '').lower()).strip('_')
        sc['asset_key'] = ak
        sc['reuse_asset_key'] = rk if (rk and rk in known_asset_keys) else ''
        if ak and ak not in known_asset_keys and not sc['reuse_asset_key']:
            known_asset_keys.append(ak)
        all_scenes.append(sc)
    time.sleep(1.0)

for idx, sc in enumerate(all_scenes):
    sc['scene_index'] = idx + 1

expanded = {
    'schema_version': '2.0',
    'target_format': 'long',
    'title': master_doc.get('title') or 'Beyond Known Documentary',
    'alt_titles': master_doc.get('alt_titles') or [],
    'thumbnail_headline': master_doc.get('thumbnail_headline') or '',
    'thumbnail_prompt': master_doc.get('thumbnail_prompt') or '',
    'opening_hook': master_doc.get('selected_hook') or (all_scenes[0].get('narration', '') if all_scenes else '')[:180],
    'description_intro': master_doc.get('description_intro') or '',
    'tags': master_doc.get('tags') or [],
    'hashtags': master_doc.get('hashtags') or ['#Documentary', '#Mystery', '#BeyondKnown'],
    'pinned_comment': master_doc.get('pinned_comment') or '',
    'story_architecture': master_doc.get('story_architecture') or {},
    'era_style_bible': era_bible,
    'scenes': all_scenes,
}
json.dump(expanded, open('expanded_blueprint.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
tot_words = sum(len(str(s.get('narration', '')).split()) for s in all_scenes)
print(f'Long-Form Blueprint ready from saved Master Script: {len(all_scenes)} shots, {tot_words} words, {len(known_asset_keys)} unique keys!', flush=True)