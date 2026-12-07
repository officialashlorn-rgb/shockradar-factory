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
- thumbnail_headline: STRICTLY 2 to 4 natural, punchy English words (e.g., "TRAPPED IN ICE", "DESERT FEEDS JUNGLE" — NEVER stiff/clunky AI phrasing!).
- thumbnail_prompt: MUST depict an unmistakable WIDE or MEDIUM HERO SCENE of the main subject itself (e.g., two wooden warships locked in jagged polar sea ice, or a colossal ancient harbor pier in stormy waves — NEVER a tiny close-up of a bell, pocket watch, coin, or obscure minor prop!). Strong contrast, authentic physical textures, dramatic cinematic lighting, readable on a tiny phone screen (NO neon sci-fi glow, NEVER write "no text" or "zero text")."""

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
        'You are a 10-year Veteran YouTube Shorts Growth Expert & Viral Storyteller (Zack D. Films physical-action pacing meets dark historical contrast) for "Beyond Known".\n'
        'ACTION-FIRST SWIPE-STOPPER LAW: NEVER start with a textbook date or trivia fact ("In 79 AD...")! Start at 00:00 RIGHT IN THE MIDDLE OF A CONCRETE PHYSICAL ACTION OR MECHANISM, escalate stakes at seconds 4-7, and drop the historical reveal as the shocking final payoff!\n'
        'YOUTUBE YPP ADVERTISER-FRIENDLY LAW: Keep conflict documentary-grade and PG-13 (avoid graphic gore/suicide/explicit blood triggers that cause yellow-dollar demonetization).\n'
        'STEP 1 — DRAFT 3 AGGRESSIVE SCROLL-STOPPING HOOKS in hook_candidates (10-14 words each):\n'
        '- Candidate 1: Immediate physical threat, sensory shock, or life-or-death stakes.\n'
        '- Candidate 2: Impossible real-world paradox.\n'
        '- Candidate 3: Brutal belief-reversal that flips a common assumption.\n'
        'STRICT HOOK LAWS:\n'
        '- NEVER start the first 3 seconds with an obscure proper noun, unfamiliar historical name, or textbook date!\n'
        '- Put the sharpest candidate into selected_hook, and describe the EXACT 00:00 physical close-up visual in hook_visual_00s (so what the title promises appears IMMEDIATELY at 0:00!).\n'
        'STEP 2 — WRITE ONE COMPLETE, COHESIVE master_narration (78 to 96 words TOTAL = ~32-38s):\n'
        '- Start verbatim with selected_hook.\n'
        '- Connect beats with natural spoken cause-and-effect momentum (NEVER literally say robotic textbook words like "Therefore", "Consequently", or "Furthermore"!).\n'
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
            + (f"VERIFIED HISTORICAL EVENT ({idea.get('exact_year', '')}): {idea.get('verified_event', '')}\nVERIFIED WIKIPEDIA SOURCE FACTS (STRICTLY GROUND ALL DATES, NAMES & EVENTS HERE — ZERO HALLUCINATION!): {idea.get('verified_facts', '')}\n" if idea.get('verified_facts') else '') +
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
        '- CLEAN FULL-SCREEN FRAME (ZERO ON-SCREEN TITLES): Set visual_component="cinematic", on_screen_headline="", and stat_value="" on EVERY cut! Let visuals and karaoke captions carry 100% of the screen.\n'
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
    # Clean Short cuts: merge any 1-word micro-fragments and cap cleanly at 12 cuts, zero on-screen titles!
    cleaned_short = []
    for sc in sc_out:
        if not isinstance(sc, dict):
            continue
        nar_s = ' '.join(str(sc.get('narration') or '').split()).strip()
        if not nar_s:
            continue
        if (len(nar_s) < 6 or len(nar_s.split()) < 2) and cleaned_short:
            cleaned_short[-1]['narration'] = (cleaned_short[-1]['narration'] + ' ' + nar_s).strip()
            continue
        sc['narration'] = nar_s
        sc['visual_component'] = 'cinematic'
        sc['chapter_label'] = ''
        sc['chapter_title'] = ''
        sc['on_screen_headline'] = ''
        sc['stat_value'] = ''
        cleaned_short.append(sc)
    while len(cleaned_short) > 12:
        # Merge the pair of adjacent scenes with the smallest combined word count
        best_j = min(range(len(cleaned_short) - 1), key=lambda j: len(cleaned_short[j]['narration'].split()) + len(cleaned_short[j+1]['narration'].split()))
        cleaned_short[best_j]['narration'] = (cleaned_short[best_j]['narration'] + ' ' + cleaned_short[best_j+1]['narration']).strip()
        cleaned_short.pop(best_j + 1)
    sc_out = cleaned_short
    for i, sc in enumerate(sc_out):
        sc['scene_index'] = i + 1
        sc['historical_period'] = sm.get('historical_period', '')
        sc['visual_context'] = sm.get('visual_context', '')
        sc['forbidden_elements'] = sm.get('forbidden_elements', '')
        sc['asset_key'] = ''
        sc['reuse_asset_key'] = ''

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
    'You are a 10-year Veteran YouTube Documentary Strategist & Emmy-caliber Showrunner (blending OnTenTV, Fern, and LEMMiNO retention craft) for "Beyond Known".\n'
    'MANDATORY RETENTION ARCHITECTURE: Build an Open-Loop Ladder with explicit RE-HOOKS around ~01:30 (end of Act 2) and ~03:00 (mid Act 3) to prevent mid-roll drop-off. Keep language 100% YouTube Advertiser-Friendly (no graphic gore triggers).\n'
    'YOUR MISSION: Write ONE complete, unforgettable, cohesive Master Documentary Script FIRST (before any shot breakdown) so the viewer CANNOT look away.\n'
    'MASTER STORYTELLING LAWS:\n'
    '1. AGGRESSIVE HOOK WITHOUT SPOILING THE PAYOFF: Draft 3 scroll-stopping hook_candidates (<=15 words each). Pick the sharpest as selected_hook. NEVER start with an obscure proper noun or textbook date ("In 552 AD..."). Do NOT spoil the whole answer in the first 10 seconds — open a burning question!\n'
    '2. CONTENT-DRIVEN NATURAL RUNTIME (ZERO PADDING!): Let the genuine depth of the story dictate its exact length — typically 4.5 to 7 tight, electric minutes (~720 to 1,050 words total across 4 crisp Acts). NEVER stretch or pad to hit 8-10 minutes! Only go longer if there are genuinely distinct, non-repetitive twists.\n'
    '3. SHOW, DO NOT LECTURE: Use concrete sensory details, human stakes, and natural spoken cause-and-effect flow (NEVER literally use stiff textbook connectors like "Therefore", "Thus", or "Furthermore"). Write crisp visual sentences (~11-18 words each) mixed with short 5-to-8-word punchlines!\n'
    '4. ZERO REPETITION & ZERO AI CLICHES: NEVER repeat any fact twice! STRICTLY FORBIDDEN to use robotic AI phrases like "Here is the hidden turning point", "Here is the twist", "What happened next changed history forever", "Scholars debate...", "Historical records show...", "Therefore", "Delve", or "Tapestry" (write like a real human HBO/Netflix documentary narrator!).\n'
    '5. FACTUAL RIGOR: Never invent fake percentages or fake statistics. Separate proven evidence from legend naturally.\n'
    '6. PACKAGING: title MUST be 32-52 chars (clean documentary authority, mobile-safe, ZERO "Part 1/2/3", STRICTLY ZERO emojis in Long-Form titles!). description_intro: 3 compelling sentences with 1-2 contextual emojis. pinned_comment: 1 sharp debate question with 1 emoji.\n'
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
        + (f"VERIFIED HISTORICAL EVENT ({idea.get('exact_year', '')}): {idea.get('verified_event', '')}\nVERIFIED WIKIPEDIA SOURCE FACTS (STRICTLY GROUND ALL DATES, NAMES & EVENTS HERE — ZERO FABRICATION!): {idea.get('verified_facts', '')}\n" if idea.get('verified_facts') else '') +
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
    '1. ZERO MID-PHRASE SLICING: EVERY shot narration MUST be 1 crisp COMPLETE sentence (or 2 very short punchy sentences) ending in proper punctuation (. ! ?). STRICTLY FORBIDDEN to break a sentence mid-phrase without terminal punctuation!\n'
    '2. FAITHFUL TO SAVED SCRIPT: Preserve the Act script words faithfully in exact sequence — DO NOT rewrite, repeat, or pad!\n'
    '3. HIGH-RETENTION FAST-CUT DOCUMENTARY PACING (~5.5-7s PER SHOT): Split EVERY SINGLE SENTENCE into its own dedicated shot (~12 to 19 words per shot = ~5.5 to 7 seconds!). NEVER lump 2 long sentences into one slow 15-second shot! Target ~38-46 shots for a 4.5-min doc and ~55-68 shots for a 6-7 min doc.\n'
    '4. ZERO ON-SCREEN TITLES OR CARDS: ALWAYS set visual_component="cinematic", chapter_label="", chapter_title="", on_screen_headline="", and stat_value="" on EVERY SINGLE SHOT! Never generate chapter title cards, stat boxes, or top-left labels (YouTube timeline chapters are handled automatically via timestamps).\n'
    '5. 100% UNIQUE PER-SHOT VISUALS (ZERO RECYCLING): ALWAYS leave reuse_asset_key="" empty! Every shot MUST have its own fresh, literal visual_spec matching the EXACT action, people, location, and scale spoken in THAT sentence (vary angles: wide establishing, medium action, tactile close-up, atmospheric silhouette).\n'
    '6. STRICT ERA-PREFIX & LITERAL PROP LOCK ON EVERY SHOT: Begin EVERY visual_spec with the exact historical century/year (e.g., "1346 medieval...") and depict the EXACT concrete weapon/object named in THAT shot narration (e.g., if narration says crossbows, describe medieval wooden crossbows, NOT spears!). NEVER use modern-bias words like "street", "shop", "city lights", "helmet", or "uniform" in historical scenes — use period-exact terms like "torch-lit muddy medieval alley", "conical iron medieval helm", or "wool tunic".\n'
    + MEDIA_ROUTING_RULES
)

all_scenes = []
known_asset_keys = []
max_flux_avail = int(payload.get('max_flux_calls') or 60)
# Reserve ~28% of FLUX pool strictly for Vision QC retries so Acts 3 & 4 NEVER run out of retry budget!
pool_shot_cap = min(54, max(28, int((max_flux_avail - 2) * 0.74)))
act_word_counts = [max(20, len(' '.join(str(a.get('full_narration') or '').split()).split())) for a in acts_scripts]
raw_targets = [max(7, min(18, int(round(wc / 15.0)))) for wc in act_word_counts]
if sum(raw_targets) > pool_shot_cap and sum(raw_targets) > 0:
    scale_f = pool_shot_cap / float(sum(raw_targets))
    act_targets = [max(6, int(round(t * scale_f))) for t in raw_targets]
else:
    act_targets = raw_targets
print(f'[Long Step 2/2] Fast-cut target across {len(acts_scripts)} Acts: {act_targets} (total={sum(act_targets)}, pool_flux={max_flux_avail})', flush=True)

for a_idx, asc in enumerate(acts_scripts):
    act_num = a_idx + 1
    act_name = str(asc.get('act_name') or f'Chapter {act_num}').strip()
    act_text = ' '.join(str(asc.get('full_narration') or '').split()).strip()
    act_wc = act_word_counts[a_idx]
    ideal_shots = act_targets[a_idx]
    recent_specs = ' | '.join(str(s.get('visual_spec', ''))[:60] for s in all_scenes[-3:])

    prompt_seg = (
        f"DOCUMENTARY TITLE: {master_doc.get('title', '')}\n"
        f"PERIOD: {era_period}\n"
        f"ALLOWED VISUAL CONTEXT: {era_vis_ctx}\n"
        f"STRICTLY FORBIDDEN ELEMENTS: {era_forbidden}\n"
        f"ACT {act_num}/{len(acts_scripts)}: {act_name}\n"
        f"{'SHOT 1 (00:00) REQUIRED VISUAL: ' + str(master_doc.get('hook_visual_00s') or '') if act_num == 1 else 'OPEN DIRECTLY WITH VIVID FULL-SCREEN VISUAL (NO chapter_card, NO on_screen_headline!)'}\n"
        f"RECENT VISUALS (DO NOT REPEAT): {recent_specs or 'None'}\n\n"
        f"SAVED ACT {act_num} NARRATION (~{act_wc} words -> MUST split into EXACTLY ~{ideal_shots} crisp 1-sentence shots, ~12-19 words each):\n"
        f"\"\"\"{act_text}\"\"\"\n\n"
        f"Visual Mix: ~20-30% real verified media (met_museum_image or wikimedia_image or stock_video/nasa_video ONLY when exact real match exists), ~70-80% ai_image (pure physical period-accurate photography with varied angles: wide, medium, tactile close-up, low-angle, ZERO 'no text' words!).\n"
        f"MANDATORY: visual_component='cinematic', on_screen_headline='', stat_value='', chapter_label='', reuse_asset_key='' on EVERY shot!\n"
        f"Vary camera_motion (push_in|pull_out|pan_left|pan_right|pan_up|snap_zoom) and transition (fade|cut|whip_pan|slide_up|zoom_punch). Use sfx_cue='silence' on ~70% of routine cuts."
    )
    print(f'[Long Step 2/2] Segmenting saved Act {act_num}/{len(acts_scripts)} ({act_wc}w -> ~{ideal_shots} shots)...', flush=True)
    seg_res = call_ai(sys_seg, prompt_seg, ACT_SEGMENT_SCHEMA, 0.55, 8192)
    act_shots = seg_res.get('scenes') or []

    # Enforce fast-cut pacing: if LLM lazily merged sentences into too few shots, run 1 targeted re-segmentation!
    min_ok_shots = max(6, int(ideal_shots * 0.75))
    if len(act_shots) < min_ok_shots:
        print(f'  -> Act {act_num} returned only {len(act_shots)} shots (target ~{ideal_shots}); enforcing 1-sentence-per-shot re-split...', flush=True)
        retry_p = (
            prompt_seg +
            f"\n\nCRITICAL PACING FIX: Your previous output had only {len(act_shots)} slow shots for {act_wc} words. "
            f"Split EVERY individual sentence into its own shot so this Act has {ideal_shots} to {ideal_shots + 2} shots (~12-18 words each), each with a distinct fresh visual_spec!"
        )
        try:
            seg_res2 = call_ai(sys_seg, retry_p, ACT_SEGMENT_SCHEMA, 0.45, 8192)
            cand_shots = seg_res2.get('scenes') or []
            if len(cand_shots) > len(act_shots):
                act_shots = cand_shots
                print(f'  -> Re-split succeeded: {len(act_shots)} fast-cut shots for Act {act_num}!', flush=True)
        except Exception as re_e:
            print(f'  -> Re-split warn: {re_e}', flush=True)

    for sc in act_shots:
        sc['act_index'] = act_num
        sc['act_name'] = act_name
        # Clean full-screen visuals: strip ALL on-screen titles/cards/stat overlays!
        sc['visual_component'] = 'cinematic'
        sc['chapter_label'] = ''
        sc['chapter_title'] = ''
        sc['on_screen_headline'] = ''
        sc['stat_value'] = ''
        sc['reuse_asset_key'] = ''
        sc['historical_period'] = era_period
        sc['visual_context'] = era_vis_ctx
        sc['forbidden_elements'] = era_forbidden
        ak = re.sub(r'[^a-z0-9_]+', '_', str(sc.get('asset_key') or '').lower()).strip('_')
        sc['asset_key'] = ak
        if ak and ak not in known_asset_keys:
            known_asset_keys.append(ak)
        all_scenes.append(sc)
    time.sleep(0.8)

for idx, sc in enumerate(all_scenes):
    sc['scene_index'] = idx + 1

expanded = {
    'schema_version': '2.0',
    'target_format': 'long',
    'title': re.sub(r'[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f]+', '', str(master_doc.get('title') or 'Beyond Known Documentary')).strip(),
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