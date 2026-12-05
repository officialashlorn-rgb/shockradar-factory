import os, sys, re, json, base64, requests

ALLOWED_VISUAL_COMPONENTS = {'cinematic', 'chapter_card', 'stat_callout', 'quote_card'}
ALLOWED_MEDIA_PROVIDERS = {'ai_image', 'wikimedia_image', 'met_museum_image', 'nasa_video', 'stock_video'}
ALLOWED_CAMERA_MOTIONS = {'push_in', 'pull_out', 'pan_left', 'pan_right', 'pan_up', 'snap_zoom'}
ALLOWED_TRANSITIONS = {'fade', 'cut', 'whip_pan', 'slide_up', 'zoom_punch'}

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

def is_nasa_safe(narration, query):
    low = f"{narration} {query}".lower()
    if any(b in low for b in SPACE_BLOCK_WORDS):
        return False
    return any(a in low for a in SPACE_ALLOW_WORDS)

def clean_slug(val):
    return re.sub(r'[^a-z0-9_]+', '_', str(val or '').lower()).strip('_')[:48]

def clean_narration_stutters(text):
    """Fixes LLM duplicate-word stutters like 'heavy wooden heavy-duty' or 'the the' cleanly."""
    t = ' '.join(str(text or '').split()).strip()
    t = re.sub(r'\b([a-zA-Z]{2,})\s+\1\b', r'\1', t, flags=re.IGNORECASE)
    t = re.sub(r'\b([a-zA-Z]{3,})\s+([a-zA-Z]+)\s+\1-[a-zA-Z]+\b', r'\1 \2', t, flags=re.IGNORECASE)
    t = re.sub(r'\s+([.,!?;:])', r'\1', t)
    return t

def validate_blueprint(bp, fmt='short'):
    """
    Validates expanded_blueprint.json against prepare_assets.py and VideoComposition.jsx contracts.
    Returns: dict(ok, errors, warnings, fixable_errors, stats)
    """
    errors = []
    fixable = []
    warnings = []
    is_long = (fmt == 'long')

    if not isinstance(bp, dict):
        return {'ok': False, 'errors': ['Blueprint root must be a JSON object'], 'fixable_errors': [], 'warnings': [], 'stats': {}}

    title = bp.get('title')
    if not isinstance(title, str) or not title.strip():
        errors.append('Missing or empty top-level "title" string')

    for arr_field in ('tags', 'hashtags'):
        val = bp.get(arr_field)
        if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
            fixable.append(f'Top-level "{arr_field}" must be a list of strings')

    scenes = bp.get('scenes')
    if not isinstance(scenes, list) or len(scenes) == 0:
        errors.append('Missing or empty "scenes" array')
        return {'ok': False, 'errors': errors, 'fixable_errors': fixable, 'warnings': warnings, 'stats': {}}

    schema_ver = str(bp.get('schema_version') or '1.0')
    total_words = 0
    seen_keys = set()
    prev_effective_asset = ''
    prev_visual_sig = ''
    consecutive_dup_visuals = 0

    for idx, sc in enumerate(scenes):
        pos = idx + 1
        if not isinstance(sc, dict):
            errors.append(f'Scene #{pos}: must be an object')
            continue

        # 1. Narration check (FATAL if truly empty; 1-word short punchline is auto-mergeable!)
        nar = sc.get('narration')
        if not isinstance(nar, str) or not nar.strip():
            errors.append(f'Scene #{pos}: missing or empty "narration"')
        elif len(nar.strip()) < 6 or len(nar.strip().split()) < 2:
            total_words += len(nar.strip().split())
            if is_long:
                errors.append(f'Scene #{pos}: missing or too-short "narration"')
            else:
                fixable.append(f'Scene #{pos}: 1-word Short cut ({nar.strip()!r}) needs merge with neighbor')
        else:
            total_words += len(nar.strip().split())

        # 2. Sequential scene_index check
        sidx = sc.get('scene_index')
        if not isinstance(sidx, int) or isinstance(sidx, bool) or sidx != pos:
            fixable.append(f'Scene #{pos}: scene_index={sidx!r} expected {pos}')

        # 3. Allowed enum checks
        vc = sc.get('visual_component')
        if vc not in ALLOWED_VISUAL_COMPONENTS:
            fixable.append(f'Scene #{pos}: invalid visual_component={vc!r}')

        # Backward compatibility: accept legacy visual_source when media_provider absent
        mp = sc.get('media_provider') or sc.get('visual_source')
        if mp not in ALLOWED_MEDIA_PROVIDERS:
            fixable.append(f'Scene #{pos}: invalid media_provider={mp!r}')

        cm = sc.get('camera_motion')
        if cm not in ALLOWED_CAMERA_MOTIONS:
            fixable.append(f'Scene #{pos}: invalid camera_motion={cm!r}')

        tr = sc.get('transition')
        if tr not in ALLOWED_TRANSITIONS:
            fixable.append(f'Scene #{pos}: invalid transition={tr!r}')

        # 4. Timing / pause_after_ms non-negative validation
        pms = sc.get('pause_after_ms', 0)
        if isinstance(pms, bool) or not isinstance(pms, (int, float)) or pms < 0 or pms > 3000:
            fixable.append(f'Scene #{pos}: invalid pause_after_ms={pms!r} (must be 0..3000)')

        if 'startFrame' in sc or 'endFrame' in sc:
            sf = sc.get('startFrame', 0)
            ef = sc.get('endFrame', 1)
            if not isinstance(sf, (int, float)) or not isinstance(ef, (int, float)) or sf < 0 or ef <= sf:
                errors.append(f'Scene #{pos}: invalid frame timing startFrame={sf!r}, endFrame={ef!r}')

        # 5. Required visual fields check
        vspec = str(sc.get('visual_spec') or '').strip()
        mquery = str(sc.get('media_query') or sc.get('stock_query') or '').strip()
        if not vspec:
            fixable.append(f'Scene #{pos}: empty "visual_spec" (required as guaranteed fallback)')

        if mp in ('wikimedia_image', 'met_museum_image', 'nasa_video', 'stock_video') and not mquery:
            fixable.append(f'Scene #{pos}: media_provider={mp!r} requires non-empty "media_query"')

        # 5b. Anti-Fragmentation & Quote/Stat sanity checks (blocks Llama mid-phrase stuttering & 2-word quote cards!)
        if is_long and isinstance(nar, str) and nar.strip():
            n_w = len(nar.strip().split())
            nar_end_clean = nar.strip().rstrip('"\' ')
            if idx < len(scenes) - 1 and not nar_end_clean.endswith(('.', '!', '?')):
                fixable.append(f'Scene #{pos}: mid-phrase narration fragment without terminal punctuation ({n_w}w)')
            elif n_w < 4 and vc not in ('chapter_card', 'quote_card'):
                fixable.append(f'Scene #{pos}: narration too short/fragmented ({n_w} words)')
        if vc == 'quote_card' and len(str(sc.get('on_screen_headline') or '').strip().split()) < 4:
            fixable.append(f'Scene #{pos}: meaningless quote_card with <4 words')
        if vc == 'stat_callout' and not str(sc.get('stat_value') or '').strip():
            fixable.append(f'Scene #{pos}: stat_callout missing stat_value')
        if idx == 0 and is_long and vc == 'chapter_card':
            fixable.append('Scene #1: 00:00 opening hook must be cinematic (not chapter_card)')
        # Verify numeric stat_value is grounded in spoken narration (catches hallucinated '100%' / '3 Elements' badges!)
        sv_chk = str(sc.get('stat_value') or '').strip()
        if sv_chk and vc in ('stat_callout', 'cinematic') and isinstance(nar, str):
            sv_nums = re.findall(r'\d+(?:\.\d+)?', sv_chk)
            if sv_nums and not any(num in nar for num in sv_nums):
                fixable.append(f'Scene #{pos}: stat_value={sv_chk!r} not grounded in narration')

        if mp == 'nasa_video' and isinstance(nar, str) and not is_nasa_safe(nar, mquery):
            fixable.append(f'Scene #{pos}: media_provider="nasa_video" mismatched with non-space narration/query')

        # 6. Reuse key integrity & anti-repetition check
        ak = clean_slug(sc.get('asset_key'))
        rk = clean_slug(sc.get('reuse_asset_key'))
        if rk:
            if rk not in seen_keys:
                fixable.append(f'Scene #{pos}: reuse_asset_key="{rk}" references unknown/future asset_key')
            elif rk == prev_effective_asset:
                fixable.append(f'Scene #{pos}: reuse_asset_key="{rk}" repeats immediately preceding shot')
        eff_asset = rk or ak
        if ak and not rk:
            seen_keys.add(ak)
        prev_effective_asset = eff_asset

        vis_sig = (str(mp or ''), mquery.lower(), vspec.lower()[:80])
        if vspec and vis_sig == prev_visual_sig and not rk:
            consecutive_dup_visuals += 1
            warnings.append(f'Scene #{pos}: visual_spec identical to previous shot')
        prev_visual_sig = vis_sig

    # 7. Shot count & word count bounds (strict for v2.0 long-form; backward-compatible for legacy v1.x & shorts)
    n_scenes = len(scenes)
    if is_long:
        if schema_ver == '2.0':
            # Fast-cut documentary pacing: accept 16..90 shots (40-70 shots typical for 4-7 min docs), >=450w!
            if n_scenes < 16 or n_scenes > 90:
                errors.append(f'Long-form v2.0 shot count {n_scenes} out of valid range (16..90)')
            if total_words < 450:
                errors.append(f'Long-form v2.0 word count {total_words} is critically low (<450 words)')
            elif total_words > 1950:
                warnings.append(f'Long-form v2.0 word count {total_words} is very long (>1950 words)')
            # Clean Full-Screen Policy: verify NO on-screen title cards/headlines clutter long-form video
            for idx_c, sc_c in enumerate(scenes):
                if not isinstance(sc_c, dict):
                    continue
                if sc_c.get('visual_component') != 'cinematic' or str(sc_c.get('on_screen_headline') or '').strip():
                    fixable.append(f'Scene #{idx_c+1}: on-screen title/card must be stripped for clean full-screen video')
        else:
            if n_scenes < 10:
                errors.append(f'Legacy long-form blueprint too short: {n_scenes} scenes')
    else:
        if n_scenes < 4 or n_scenes > 14:
            fixable.append(f'Short blueprint scene count {n_scenes} out of valid range (4..14)')
        if total_words < 12:
            errors.append(f'Short blueprint word count {total_words} is critically low (<12 words)')
        elif total_words < 38:
            fixable.append(f'Short blueprint word count {total_words} is too short (need 45..100 words)')
        elif total_words < 55:
            warnings.append(f'Short blueprint word count {total_words} is compact (~{round(total_words/2.5)}s)')

    all_issues = errors + fixable
    est_sec = round((total_words / 2.45) + sum(min(0.55, max(0.0, float(s.get('pause_after_ms') or 220) / 1000.0)) for s in scenes if isinstance(s, dict)), 1)
    stats = {
        'format': fmt,
        'schema_version': schema_ver,
        'scene_count': n_scenes,
        'total_words': total_words,
        'estimated_duration_sec': est_sec,
        'unique_asset_keys': len(seen_keys),
        'consecutive_dup_visuals': consecutive_dup_visuals,
    }
    return {
        'ok': len(all_issues) == 0,
        'errors': errors,
        'fixable_errors': fixable,
        'warnings': warnings,
        'stats': stats,
    }

def auto_repair_once(bp, fmt='short', ai_json_url='', cb_token='', job_id=''):
    """
    Performs AT MOST ONE bounded auto-repair pass for fixable Blueprint issues.
    Never fabricates empty narration silently without AI; never hides fatal structural defects.
    """
    if not isinstance(bp, dict):
        return bp, ['Cannot repair non-object blueprint']

    repairs = []
    is_long = (fmt == 'long')

    if not isinstance(bp.get('tags'), list) or not all(isinstance(x, str) for x in bp.get('tags', [])):
        bp['tags'] = [str(x).strip() for x in (bp.get('tags') or []) if str(x).strip()] or (
            ['beyond known', 'history documentary', 'ancient history'] if is_long else ['beyond known', 'youtube shorts', 'history facts']
        )
        repairs.append('Normalized top-level tags list')

    if not isinstance(bp.get('hashtags'), list) or not all(isinstance(x, str) for x in bp.get('hashtags', [])):
        bp['hashtags'] = [str(x).strip() for x in (bp.get('hashtags') or []) if str(x).strip()] or (
            ['#History', '#Documentary', '#BeyondKnown'] if is_long else ['#Shorts', '#History', '#BeyondKnown']
        )
        repairs.append('Normalized top-level hashtags list')

    scenes = bp.get('scenes')
    if not isinstance(scenes, list):
        return bp, repairs

    era_bible = bp.get('era_style_bible') if isinstance(bp.get('era_style_bible'), dict) else {}
    era_hint = str(era_bible.get('period_label') or 'historical documentary')
    seen_keys = set()
    prev_eff = ''
    motion_cycle = ['push_in', 'pan_right', 'pull_out', 'pan_left', 'pan_up']
    trans_cycle = ['fade', 'cut', 'fade', 'whip_pan']

    for idx, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            continue
        pos = idx + 1

        # Fix sequential index
        if sc.get('scene_index') != pos:
            sc['scene_index'] = pos
            repairs.append(f'S{pos}: fixed scene_index')

        # Normalize visual_component
        if sc.get('visual_component') not in ALLOWED_VISUAL_COMPONENTS:
            sc['visual_component'] = 'cinematic'
            repairs.append(f'S{pos}: defaulted visual_component to cinematic')

        # Normalize media_provider (preserving legacy visual_source)
        mp = sc.get('media_provider') or sc.get('visual_source') or 'ai_image'
        if mp not in ALLOWED_MEDIA_PROVIDERS:
            mp = 'ai_image'
            repairs.append(f'S{pos}: normalized invalid media_provider to ai_image')
        sc['media_provider'] = mp

        # Normalize media_query (preserving legacy stock_query)
        mq = str(sc.get('media_query') or sc.get('stock_query') or '').strip()
        sc['media_query'] = mq

        raw_nar_v = str(sc.get('narration') or '').strip()
        nar = clean_narration_stutters(raw_nar_v)
        if nar != raw_nar_v:
            sc['narration'] = nar
            repairs.append(f'S{pos}: cleaned duplicated stutter words in narration')

        # NASA domain safety auto-repair -> switch to ai_image so dinosaurs never get stars
        if mp == 'nasa_video' and not is_nasa_safe(nar, mq):
            sc['media_provider'] = 'ai_image'
            mp = 'ai_image'
            repairs.append(f'S{pos}: downgraded domain-mismatched nasa_video to ai_image')

        # External media missing query -> downgrade to ai_image
        if mp in ('wikimedia_image', 'met_museum_image', 'nasa_video', 'stock_video') and not mq:
            sc['media_provider'] = 'ai_image'
            repairs.append(f'S{pos}: external provider missing media_query -> switched to ai_image')

        # Downgrade meaningless quote_card / empty stat_callout cleanly
        if sc.get('visual_component') == 'quote_card' and len(str(sc.get('on_screen_headline') or '').strip().split()) < 4:
            sc['visual_component'] = 'cinematic'
            sc['on_screen_headline'] = ''
            repairs.append(f'S{pos}: downgraded <4-word quote_card to cinematic')
        if sc.get('visual_component') == 'stat_callout' and not str(sc.get('stat_value') or '').strip():
            sc['visual_component'] = 'cinematic'
            repairs.append(f'S{pos}: downgraded empty stat_callout to cinematic')
        # Never allow chapter_card at 00:00 (Scene #1)
        if idx == 0 and is_long and sc.get('visual_component') == 'chapter_card':
            sc['visual_component'] = 'cinematic'
            sc['chapter_label'] = ''
            sc['chapter_title'] = ''
            sc['on_screen_headline'] = ''
            repairs.append('S1: converted 00:00 chapter_card to pure cinematic hook')
        # Strip ungrounded numeric stat_value badges (e.g., '100%' or '3 Elements' not in narration)
        sv_cur = str(sc.get('stat_value') or '').strip()
        if sv_cur and sc.get('visual_component') in ('stat_callout', 'cinematic') and nar:
            sv_nums = re.findall(r'\d+(?:\.\d+)?', sv_cur)
            if sv_nums and not any(num in nar for num in sv_nums):
                sc['stat_value'] = ''
                if sc.get('visual_component') == 'stat_callout':
                    sc['visual_component'] = 'cinematic'
                    sc['on_screen_headline'] = ''
                repairs.append(f'S{pos}: stripped ungrounded stat_value={sv_cur!r}')

        # Fill missing visual_spec from narration + era
        if not str(sc.get('visual_spec') or '').strip() and nar:
            sc['visual_spec'] = f'Cinematic 16:9 {era_hint} documentary photograph illustrating: {nar[:180]}, realistic naturalistic lighting'
            repairs.append(f'S{pos}: synthesized fallback visual_spec from narration')

        # Normalize camera_motion & transition
        if sc.get('camera_motion') not in ALLOWED_CAMERA_MOTIONS:
            sc['camera_motion'] = motion_cycle[idx % len(motion_cycle)]
            repairs.append(f'S{pos}: normalized camera_motion')

        if sc.get('transition') not in ALLOWED_TRANSITIONS:
            sc['transition'] = trans_cycle[idx % len(trans_cycle)]
            repairs.append(f'S{pos}: normalized transition')

        # Clamp pause_after_ms
        pms = sc.get('pause_after_ms', 220 if is_long else 110)
        if isinstance(pms, bool) or not isinstance(pms, (int, float)) or pms < 0 or pms > 3000:
            sc['pause_after_ms'] = 220 if is_long else 110
            repairs.append(f'S{pos}: clamped invalid pause_after_ms')
        else:
            sc['pause_after_ms'] = int(round(pms))

        # Ensure optional string fields exist cleanly for downstream consumers
        for opt_s in ('chapter_label', 'chapter_title', 'on_screen_headline', 'stat_value', 'sfx_cue'):
            if sc.get(opt_s) is None:
                sc[opt_s] = ''

        # Clean & verify asset_key / reuse_asset_key
        ak = clean_slug(sc.get('asset_key'))
        rk = clean_slug(sc.get('reuse_asset_key'))
        if rk and (rk not in seen_keys or rk == prev_eff):
            rk = ''
            repairs.append(f'S{pos}: cleared invalid/consecutive reuse_asset_key')
        sc['asset_key'] = ak
        sc['reuse_asset_key'] = rk
        if ak and not rk:
            seen_keys.add(ak)
        prev_eff = rk or ak

    # Auto-merge broken mid-phrase narration fragments in Long-Form (eliminates stuttering cuts!)
    if is_long and len(scenes) >= 2:
        merged = []
        i_m = 0
        merged_count = 0
        while i_m < len(scenes):
            cur = scenes[i_m]
            if not isinstance(cur, dict):
                i_m += 1
                continue
            nar_c = str(cur.get('narration') or '').strip()
            # Merge with next shot in the same Act if broken mid-phrase OR <7 words (and next isn't a chapter_card)
            while (
                i_m + 1 < len(scenes)
                and isinstance(scenes[i_m + 1], dict)
                and scenes[i_m + 1].get('visual_component') != 'chapter_card'
                and scenes[i_m + 1].get('act_index') == cur.get('act_index')
                and len(nar_c.split()) >= 2
                and (
                    (not nar_c.rstrip('"\' ').endswith(('.', '!', '?')))
                    or (len(nar_c.split()) < 4 and cur.get('visual_component') not in ('chapter_card', 'quote_card'))
                )
            ):
                nxt = scenes[i_m + 1]
                nar_n = str(nxt.get('narration') or '').strip()
                nar_c = f'{nar_c} {nar_n}'.strip()
                cur['narration'] = nar_c
                i_m += 1
                merged_count += 1
            if nar_c and not nar_c.rstrip('"\' ').endswith(('.', '!', '?')):
                cur['narration'] = nar_c + '.'
            merged.append(cur)
            i_m += 1
        if merged_count > 0:
            scenes[:] = merged
            for idx_r, sc_r in enumerate(scenes):
                sc_r['scene_index'] = idx_r + 1
            repairs.append(f'Merged {merged_count} mid-phrase narration fragments into complete sentences')

        # Clean Full-Screen Policy: strip ALL on-screen titles, chapter cards, stat callouts & quote overlays!
        stripped_ui = 0
        for sc_h in scenes:
            if (
                sc_h.get('visual_component') != 'cinematic'
                or str(sc_h.get('on_screen_headline') or '').strip()
                or str(sc_h.get('stat_value') or '').strip()
                or str(sc_h.get('chapter_label') or '').strip()
            ):
                sc_h['visual_component'] = 'cinematic'
                sc_h['chapter_label'] = ''
                sc_h['chapter_title'] = ''
                sc_h['on_screen_headline'] = ''
                sc_h['stat_value'] = ''
                stripped_ui += 1
        if stripped_ui > 0:
            repairs.append(f'Stripped on-screen titles/cards from {stripped_ui} shots (clean full-screen video)')

    # Optional AI single-shot repair ONLY if v2.0 long-form came up critically short (<16 shots)
    if is_long and str(bp.get('schema_version') or '') == '2.0' and 8 <= len(scenes) < 16 and ai_json_url and cb_token and job_id:
        needed = 20 - len(scenes)
        try:
            repair_schema = {
                'type': 'OBJECT',
                'properties': {
                    'extra_scenes': {
                        'type': 'ARRAY',
                        'items': {
                            'type': 'OBJECT',
                            'properties': {
                                'insert_after_act': {'type': 'INTEGER'},
                                'narration': {'type': 'STRING'},
                                'visual_component': {'type': 'STRING'},
                                'media_provider': {'type': 'STRING'},
                                'media_query': {'type': 'STRING'},
                                'visual_spec': {'type': 'STRING'},
                                'asset_key': {'type': 'STRING'},
                                'camera_motion': {'type': 'STRING'},
                                'transition': {'type': 'STRING'},
                                'sfx_cue': {'type': 'STRING'},
                                'pause_after_ms': {'type': 'INTEGER'},
                            },
                            'required': ['insert_after_act', 'narration', 'visual_component', 'media_provider', 'media_query', 'visual_spec', 'asset_key', 'camera_motion', 'transition', 'sfx_cue', 'pause_after_ms'],
                        },
                    }
                },
                'required': ['extra_scenes'],
            }
            r = requests.post(
                ai_json_url,
                headers={'x-cb-token': cb_token},
                json={
                    'job_id': job_id,
                    'system': 'You are a documentary editor adding rich bridging historical shots to reach 45-55 total shots without repetition.',
                    'prompt': f"Documentary: {bp.get('title', '')}. Currently {len(scenes)} shots. Write {needed} additional non-repetitive historical evidence/detail shots (22-30 words each) to enrich Acts 2, 3, and 4.",
                    'schema': repair_schema,
                    'temperature': 0.6,
                    'max_tokens': 4096,
                },
                timeout=60,
            )
            if r.ok and r.json().get('ok'):
                extras = (r.json().get('data') or {}).get('extra_scenes') or []
                for ex in extras:
                    act_i = max(2, min(4, int(ex.get('insert_after_act') or 3)))
                    ins_idx = len(scenes) - 1
                    for j_i, existing in enumerate(scenes):
                        if int(existing.get('act_index') or 0) == act_i:
                            ins_idx = j_i + 1
                    scenes.insert(ins_idx, {
                        'act_index': act_i,
                        'act_name': scenes[max(0, ins_idx - 1)].get('act_name', f'Chapter {act_i}'),
                        'chapter_label': '',
                        'chapter_title': '',
                        'narration': str(ex.get('narration') or '').strip(),
                        'visual_component': ex.get('visual_component') if ex.get('visual_component') in ALLOWED_VISUAL_COMPONENTS else 'cinematic',
                        'media_provider': ex.get('media_provider') if ex.get('media_provider') in ALLOWED_MEDIA_PROVIDERS else 'ai_image',
                        'media_query': str(ex.get('media_query') or '').strip(),
                        'visual_spec': str(ex.get('visual_spec') or '').strip() or f'Cinematic {era_hint} documentary photograph, realistic lighting',
                        'asset_key': clean_slug(ex.get('asset_key')),
                        'reuse_asset_key': '',
                        'on_screen_headline': '',
                        'stat_value': '',
                        'camera_motion': ex.get('camera_motion') if ex.get('camera_motion') in ALLOWED_CAMERA_MOTIONS else 'push_in',
                        'transition': ex.get('transition') if ex.get('transition') in ALLOWED_TRANSITIONS else 'fade',
                        'sfx_cue': str(ex.get('sfx_cue') or 'silence'),
                        'pause_after_ms': max(0, min(600, int(ex.get('pause_after_ms') or 200))),
                    })
                for idx2, sc2 in enumerate(scenes):
                    sc2['scene_index'] = idx2 + 1
                repairs.append(f'AI-repaired shot count (+{len(extras)} shots -> {len(scenes)} total)')
        except Exception as e:
            repairs.append(f'AI shot-count repair skipped: {e}')

    # Deterministic Short-Form auto-repair (merge 1-word micro-cuts, merge >12 excess cuts, split <4 under-segmented cuts, strip titles!)
    if not is_long and len(scenes) >= 1:
        # 1) Strip on-screen titles/cards for clean full-screen Shorts
        for sc_s in scenes:
            if isinstance(sc_s, dict):
                sc_s['visual_component'] = 'cinematic'
                sc_s['chapter_label'] = ''
                sc_s['chapter_title'] = ''
                sc_s['on_screen_headline'] = ''
                sc_s['stat_value'] = ''
        # 2) Merge any 1-word / <6-char micro-cuts with adjacent scene (eliminates fatal 'too-short narration' crashes!)
        i_s = 0
        s_merged = 0
        while i_s < len(scenes) and len(scenes) > 1:
            nar_s = str(scenes[i_s].get('narration') or '').strip()
            if len(nar_s) < 6 or len(nar_s.split()) < 2:
                if i_s > 0:
                    scenes[i_s - 1]['narration'] = (str(scenes[i_s - 1].get('narration') or '').strip() + ' ' + nar_s).strip()
                    scenes.pop(i_s)
                else:
                    scenes[1]['narration'] = (nar_s + ' ' + str(scenes[1].get('narration') or '').strip()).strip()
                    scenes.pop(0)
                s_merged += 1
                continue
            i_s += 1
        if s_merged > 0:
            repairs.append(f'Merged {s_merged} 1-word Short micro-cuts with neighbor')
        # 3) If Short has >12 cuts (e.g. Gemini returned 13-16 cuts), merge shortest adjacent pairs cleanly down to 12!
        over_merged = 0
        while len(scenes) > 12:
            best_j = min(range(len(scenes) - 1), key=lambda j: len(str(scenes[j].get('narration') or '').split()) + len(str(scenes[j+1].get('narration') or '').split()))
            scenes[best_j]['narration'] = (str(scenes[best_j].get('narration') or '').strip() + ' ' + str(scenes[best_j+1].get('narration') or '').strip()).strip()
            scenes.pop(best_j + 1)
            over_merged += 1
        if over_merged > 0:
            repairs.append(f'Merged {over_merged} excess Short cuts down to {len(scenes)} cuts')
        # 4) If Short was under-segmented (<4 scenes) yet has >=24 words, split longest scenes cleanly into >=6 cuts!
        under_splits = 0
        while len(scenes) < 6 and sum(len(str(s.get('narration') or '').split()) for s in scenes) >= 24:
            big_j = max(range(len(scenes)), key=lambda j: len(str(scenes[j].get('narration') or '').split()))
            toks = str(scenes[big_j].get('narration') or '').split()
            if len(toks) < 8:
                break
            mid = len(toks) // 2
            left_txt = ' '.join(toks[:mid]).strip()
            right_txt = ' '.join(toks[mid:]).strip()
            clone = dict(scenes[big_j])
            scenes[big_j]['narration'] = left_txt
            clone['narration'] = right_txt
            clone['camera_motion'] = motion_cycle[(big_j + 1) % len(motion_cycle)]
            scenes.insert(big_j + 1, clone)
            under_splits += 1
        if under_splits > 0:
            repairs.append(f'Split under-segmented Short into {len(scenes)} cuts')
        for idx_s, sc_s in enumerate(scenes):
            sc_s['scene_index'] = idx_s + 1

    # Optional AI single-shot repair if a Short blueprint came back too brief (<50 words)
    if not is_long and len(scenes) >= 4 and ai_json_url and cb_token and job_id:
        cur_wc = sum(len(str(s.get('narration', '')).split()) for s in scenes if isinstance(s, dict))
        if 12 <= cur_wc < 50:
            try:
                exp_schema = {
                    'type': 'OBJECT',
                    'properties': {
                        'narrations': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
                    },
                    'required': ['narrations'],
                }
                orig_lines = [f"{i+1}. {str(s.get('narration', '')).strip()}" for i, s in enumerate(scenes)]
                r = requests.post(
                    ai_json_url,
                    headers={'x-cb-token': cb_token},
                    json={
                        'job_id': job_id,
                        'system': 'You are a YouTube Shorts documentary writer. Expand each brief line into a punchy 12-16 word spoken narration sentence while keeping the exact same topic, accuracy, and loop ending.',
                        'prompt': f"TITLE: {bp.get('title', '')}\nExpand these {len(scenes)} lines (currently only {cur_wc} words total) into {len(scenes)} vivid narration sentences totaling 75-92 words:\n" + "\n".join(orig_lines),
                        'schema': exp_schema,
                        'temperature': 0.55,
                        'max_tokens': 1600,
                    },
                    timeout=50,
                )
                if r.ok and r.json().get('ok'):
                    new_nars = (r.json().get('data') or {}).get('narrations') or []
                    if len(new_nars) >= len(scenes):
                        for i_n, sc_n in enumerate(scenes):
                            txt_n = str(new_nars[i_n] or '').strip()
                            if len(txt_n.split()) >= 6:
                                sc_n['narration'] = txt_n
                        new_wc = sum(len(str(s.get('narration', '')).split()) for s in scenes)
                        repairs.append(f'AI-expanded thin Short narration ({cur_wc} -> {new_wc} words)')
            except Exception as e:
                repairs.append(f'AI Short expansion skipped: {e}')

    return bp, repairs

def run_cli():
    payload = json.loads(base64.b64decode(os.environ['PAYLOAD_B64']).decode('utf-8')) if os.environ.get('PAYLOAD_B64') else {}
    fmt = payload.get('format', 'short')
    bp_path = 'expanded_blueprint.json'
    if not os.path.exists(bp_path):
        raise RuntimeError('BLUEPRINT_VALIDATION_FAILED: expanded_blueprint.json not found!')

    bp = json.load(open(bp_path, encoding='utf-8'))
    first = validate_blueprint(bp, fmt)
    repaired = False
    repair_log = []

    if not first['ok']:
        print(f'Blueprint initial check found {len(first["errors"])} errors and {len(first["fixable_errors"])} fixable issues. Running 1 auto-repair pass...', flush=True)
        bp, repair_log = auto_repair_once(
            bp,
            fmt=fmt,
            ai_json_url=payload.get('ai_json_url', ''),
            cb_token=payload.get('cb_token', ''),
            job_id=os.environ.get('JOB_ID', ''),
        )
        repaired = True
        final_res = validate_blueprint(bp, fmt)
    else:
        final_res = first

    report = {
        'pass': final_res['ok'],
        'repaired': repaired,
        'repair_actions': repair_log[:25],
        'errors': final_res['errors'],
        'fixable_errors': final_res['fixable_errors'],
        'warnings': final_res['warnings'][:20],
        'stats': final_res['stats'],
    }
    json.dump(report, open('validation_report.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=2)

    if not final_res['ok']:
        all_err = final_res['errors'] + final_res['fixable_errors']
        print('BLUEPRINT VALIDATION FAILED:', json.dumps(report, ensure_ascii=False), flush=True)
        raise RuntimeError('BLUEPRINT_VALIDATION_FAILED: ' + '; '.join(all_err[:8]))

    if repaired:
        json.dump(bp, open(bp_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print(f'Blueprint VALIDATED cleanly! repaired={repaired} stats={final_res["stats"]} warnings={len(final_res["warnings"])}', flush=True)

if __name__ == '__main__':
    run_cli()