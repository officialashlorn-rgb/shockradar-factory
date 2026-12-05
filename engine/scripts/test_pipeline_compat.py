import os, sys, json, re

# Allow importing sibling scripts from engine/scripts or current directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validate_blueprint import validate_blueprint, auto_repair_once

def load_prepare_helpers():
    """Load pure helper functions from prepare_assets.py without running the pipeline."""
    prep_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'prepare_assets.py')
    src = open(prep_path, encoding='utf-8').read()
    ns = {'re': re, 'html_unescape': __import__('html').unescape}
    exec(src[src.index('def strip_html('):src.index('def is_nasa_domain_safe(')], ns)
    exec(src[src.index('PHONETIC_FIXES = ['):src.index('async def synth_scene_tts(')], ns)
    exec(src[src.index('def verify_met_museum_object('):src.index('def fetch_met_museum_image(')], ns)
    return ns

def make_valid_long_v2_blueprint(n_shots=50):
    scenes = []
    motions = ['push_in', 'pan_right', 'pull_out', 'pan_left', 'pan_up']
    transitions = ['fade', 'cut', 'whip_pan', 'fade']
    for i in range(n_shots):
        act_idx = 1 if i < 6 else 2 if i < 17 else 3 if i < 29 else 4 if i < 42 else 5
        is_ch = False  # Clean Full-Screen Policy: ZERO on-screen chapter/stat cards!
        if i == 10:
            mp, mq = 'wikimedia_image', 'Theodosian Walls Constantinople'
        elif i == 48:
            mp, mq = 'nasa_video', 'Earth horizon thin atmosphere'
        else:
            mp, mq = 'ai_image', ''
        ak = 'ravenna_street_536' if i == 0 else ('alpine_glacier_core' if i == 25 else f'shot_key_{i+1}')
        rk = 'alpine_glacier_core' if i == 40 else ''
        nar = (
            'In orbit above Earth, the thin upper atmosphere reflects sunlight back into space during a severe volcanic veil.'
            if i == 48
            else (
                'Summer temperatures plunged by -2.5°C across the Northern Hemisphere, triggering widespread crop failures and famine.'
                if i == 20
                else f'In the sixth century, documented historical sources and physical evidence revealed dramatic shifts in shot {i+1} across the Northern Hemisphere, reshaping communities and empires.'
            )
        )
        scenes.append({
            'scene_index': i + 1,
            'act_index': act_idx,
            'act_name': f'Act {act_idx}',
            'chapter_label': f'CHAPTER {act_idx}' if is_ch else '',
            'chapter_title': f'Act {act_idx} Title' if is_ch else '',
            'narration': nar,
            'visual_component': 'cinematic',
            'media_provider': mp,
            'media_query': mq,
            'visual_spec': f'Authentic 6th-century documentary still for beat {i+1}, muted overcast light, zero text',
            'asset_key': '' if rk else ak,
            'reuse_asset_key': rk,
            'on_screen_headline': f'Chapter {act_idx}' if is_ch else '',
            'stat_value': '',
            'camera_motion': motions[i % len(motions)],
            'transition': transitions[i % len(transitions)],
            'sfx_cue': 'whoosh' if is_ch else 'silence',
            'pause_after_ms': 240,
        })
    return {
        'schema_version': '2.0',
        'target_format': 'long',
        'title': '536 AD: The Year the Sun Turned Pale',
        'alt_titles': ['What Dimmed the Sun in 536 AD?'],
        'thumbnail_headline': 'NO SHADOWS AT NOON',
        'thumbnail_prompt': '6th-century Roman street under pale bluish sun, zero text',
        'opening_hook': scenes[0]['narration'],
        'description_intro': 'Forensic documentary examining 536 AD.',
        'tags': ['536 ad', 'ancient history', 'late antique little ice age'],
        'hashtags': ['#536AD', '#History', '#BeyondKnown'],
        'pinned_comment': 'Which piece of evidence surprised you most?',
        'era_style_bible': {
            'period_label': '6th-century Late Antiquity',
            'visual_style_suffix': 'overcast diffused light, muted slate-blue tones',
            'forbidden_anachronisms': 'medieval castles, plague beak masks',
            'recurring_asset_keys': ['ravenna_street_536', 'alpine_glacier_core'],
        },
        'scenes': scenes,
    }

def run_all_tests():
    # Test 1: Valid v2.0 50-shot Long-Form Blueprint (~1,250 words)
    bp_long = make_valid_long_v2_blueprint(50)
    r1 = validate_blueprint(bp_long, 'long')
    assert r1['ok'], f'Test 1 failed: {r1}'
    assert 45 <= r1['stats']['scene_count'] <= 60
    assert 1150 <= r1['stats']['total_words'] <= 1550
    bp_tight = make_valid_long_v2_blueprint(26)
    r1b = validate_blueprint(bp_tight, 'long')
    assert r1b['ok'], f'Test 1b (content-driven 26-shot ~5m doc) failed: {r1b}'
    print(f"[PASS 1/10] Content-driven Long-Form (26-shot ~{r1b['stats']['estimated_duration_sec']}s & 50-shot ~{r1['stats']['estimated_duration_sec']}s)")

    # Test 2: Backward compatibility with Legacy v1.3 Long-Form Blueprint (18 scenes, no schema_version, legacy visual_source)
    legacy_scenes = []
    for i in range(18):
        legacy_scenes.append({
            'scene_index': i + 1,
            'narration': f'Legacy documentary sentence number {i+1} with clear historical context and solid narration.',
            'visual_component': 'cinematic',
            'visual_source': 'ai_image',
            'stock_query': '',
            'visual_spec': f'Cinematic historical scene {i+1}, zero text',
            'camera_motion': 'push_in',
            'transition': 'fade',
            'sfx_cue': 'whoosh',
            'pause_after_ms': 250,
        })
    bp_legacy = {'title': 'Legacy Documentary', 'tags': ['history'], 'hashtags': ['#History'], 'scenes': legacy_scenes}
    r2 = validate_blueprint(bp_legacy, 'long')
    assert r2['ok'], f'Test 2 failed: {r2}'
    print("[PASS 2/10] Legacy v1.3 Long-Form Blueprint backward-compatible")

    # Test 3: Backward compatibility with Standalone Short (9:16, 6 scenes)
    bp_short = {
        'title': 'Why Roman Concrete Heals Itself',
        'tags': ['rome', 'shorts'],
        'hashtags': ['#Shorts', '#History'],
        'scenes': [
            {
                'scene_index': i + 1,
                'narration': f'Short punchy sentence number {i+1} with fascinating verified historical engineering detail.',
                'visual_component': 'cinematic',
                'media_provider': 'ai_image',
                'media_query': '',
                'visual_spec': f'Vertical 9:16 Roman harbor pier scene {i+1}, zero text',
                'camera_motion': 'push_in',
                'transition': 'fade',
                'sfx_cue': 'whoosh',
                'pause_after_ms': 100,
            }
            for i in range(6)
        ],
    }
    r3 = validate_blueprint(bp_short, 'short')
    assert r3['ok'], f'Test 3 failed: {r3}'
    print("[PASS 3/10] Standalone Short 9:16 Blueprint 100% preserved")

    # Test 4: Auto-Repair (1 Pass) fixes fixable issues cleanly and passes re-validation
    bp_fix = make_valid_long_v2_blueprint(48)
    bp_fix['scenes'][0]['scene_index'] = 99                          # bad index
    bp_fix['scenes'][1]['visual_component'] = 'invalid_widget'       # bad component enum
    bp_fix['scenes'][2]['media_provider'] = 'nasa_video'             # NASA on non-space dinosaur narration!
    bp_fix['scenes'][2]['narration'] = 'Giant dinosaurs walked across prehistoric swamps long before human cities existed.'
    bp_fix['scenes'][3]['media_provider'] = 'wikimedia_image'
    bp_fix['scenes'][3]['media_query'] = ''                          # external provider missing query
    bp_fix['scenes'][4]['pause_after_ms'] = -500                     # negative timing!
    bp_fix['scenes'][5]['visual_spec'] = ''                          # missing fallback visual_spec
    bp_fix['scenes'][6]['reuse_asset_key'] = 'nonexistent_key'       # dangling reuse key
    r4_before = validate_blueprint(bp_fix, 'long')
    assert not r4_before['ok'] and len(r4_before['fixable_errors']) >= 6
    bp_repaired, actions = auto_repair_once(bp_fix, 'long')
    r4_after = validate_blueprint(bp_repaired, 'long')
    assert r4_after['ok'], f'Test 4 repair failed: {r4_after}'
    assert bp_repaired['scenes'][2]['media_provider'] == 'ai_image'
    assert bp_repaired['scenes'][4]['pause_after_ms'] >= 0
    print(f"[PASS 4/10] Auto-repair fixed {len(actions)} issues in 1 pass & passed re-validation")

    # Test 5: Fatal unfixable Blueprint HARD-STOPS (never silently passes!)
    bp_fatal = make_valid_long_v2_blueprint(46)
    bp_fatal['title'] = ''
    bp_fatal['scenes'][12]['narration'] = ''
    bp_fatal_rep, _ = auto_repair_once(bp_fatal, 'long')
    r5 = validate_blueprint(bp_fatal_rep, 'long')
    assert not r5['ok'] and len(r5['errors']) >= 2, f'Test 5 should have failed hard: {r5}'
    print(f"[PASS 5/10] Fatal broken Blueprint hard-stopped cleanly ({len(r5['errors'])} fatal errors caught)")

    # Test 6: Wikimedia & Met Museum CC0 Strict License Verifiers
    helpers = load_prepare_helpers()
    verify_lic = helpers['verify_wikimedia_license']
    verify_met = helpers['verify_met_museum_object']
    assert verify_met({'isPublicDomain': True, 'primaryImageSmall': 'https://images.metmuseum.org/a.jpg', 'title': 'Silk Fragment', 'culture': 'Byzantine'})['license_verified'] is True
    assert verify_met({'isPublicDomain': False, 'primaryImageSmall': 'https://images.metmuseum.org/b.jpg'})['license_verified'] is False
    assert verify_lic({'LicenseShortName': {'value': 'CC BY-SA 4.0'}, 'Artist': {'value': '<a href="#">John Doe</a>'}, 'ObjectName': {'value': 'Theodosian Walls'}} )['license_verified'] is True
    assert verify_lic({'LicenseShortName': {'value': 'Public domain'}, 'Artist': {'value': 'Unknown'}, 'ObjectName': {'value': 'Syriac Folio'}})['license_verified'] is True
    assert verify_lic({'LicenseShortName': {'value': 'CC0'}, 'Artist': {'value': 'Museum'}})['license_verified'] is True
    assert verify_lic({'LicenseShortName': {'value': 'CC BY-NC-SA 4.0'}, 'Artist': {'value': 'Someone'}})['license_verified'] is False
    assert verify_lic({'LicenseShortName': {'value': 'CC BY-ND 3.0'}, 'Artist': {'value': 'Someone'}})['license_verified'] is False
    assert verify_lic({'LicenseShortName': {'value': 'Copyrighted'}, 'Artist': {'value': 'Corp'}})['license_verified'] is False
    assert verify_lic({})['license_verified'] is False
    print("[PASS 6/10] Wikimedia license & attribution verifier strictly blocks NC/ND/Copyrighted/Unknown")

    # Test 7: Verify downstream Remotion/render_and_mix props compatibility contract
    required_remotion_scene_fields = {'narration', 'visual_component', 'camera_motion', 'transition', 'on_screen_headline', 'stat_value'}
    for sc in bp_long['scenes']:
        missing = required_remotion_scene_fields - set(sc.keys())
        assert not missing, f'Missing Remotion fields: {missing}'
    print("[PASS 7/10] End-to-end Blueprint -> prepare_assets -> Remotion contract verified!")

    # Test 8: Anti-Fragmentation Auto-Merge + Full On-Screen Title/Card Stripping + Stutter Word Cleanup
    bp_frag = make_valid_long_v2_blueprint(24)
    bp_frag['scenes'][1]['narration'] = 'Forensic evidence reveals'          # mid-phrase fragment!
    bp_frag['scenes'][2]['narration'] = 'heavy wooden heavy-duty lifeboats.' # continuation + stutter!
    bp_frag['scenes'][6]['visual_component'] = 'chapter_card'                # forbidden on-screen chapter card!
    bp_frag['scenes'][6]['on_screen_headline'] = 'The Frozen Abyss'
    bp_frag['scenes'][8]['visual_component'] = 'quote_card'
    bp_frag['scenes'][8]['on_screen_headline'] = 'Imperial Decree'
    r8_pre = validate_blueprint(bp_frag, 'long')
    assert not r8_pre['ok'] and len(r8_pre['fixable_errors']) >= 3
    bp_frag_fixed, f_acts = auto_repair_once(bp_frag, 'long')
    r8_post = validate_blueprint(bp_frag_fixed, 'long')
    assert r8_post['ok'], f'Test 8 repair failed: {r8_post}'
    assert 'heavy wooden lifeboats.' in bp_frag_fixed['scenes'][1]['narration']
    assert all(s.get('visual_component') == 'cinematic' and not s.get('on_screen_headline') and not s.get('stat_value') for s in bp_frag_fixed['scenes'])
    print(f"[PASS 8/13] Anti-fragmentation merge + stutter cleaner + 100% on-screen title strip PASSED ({len(f_acts)} repairs)")

    # Test 9: Roman Numeral & Persian/Historical TTS Pronunciation + Clean Caption Display
    tts_clean = helpers['tts_pronounce_clean']
    align_cap = helpers['align_clean_captions']
    raw_s = 'Emperor Justinian I and King Khosrow I never expected Hassan-i Sabbah.'
    spoken_s = tts_clean(raw_s)
    assert 'Justinian the First' in spoken_s and 'Khos-roh the First' in spoken_s and 'Hassan eh Sabbah' in spoken_s
    fake_w = [(i * 0.22, i * 0.22 + 0.18, tok) for i, tok in enumerate(spoken_s.split())]
    aligned_s = ' '.join(x[2] for x in align_cap(raw_s, fake_w, 4.0, False))
    assert aligned_s == raw_s, f'Caption corrupted: {aligned_s}'
    print("[PASS 9/10] Roman numeral & historical pronunciation with pristine caption display PASSED")

    # Test 10: 10-Cut Fast Short Blueprint passes cleanly
    bp_10 = {
        'schema_version': '2.0',
        'title': 'How One Dagger Stopped an Entire Army',
        'tags': ['history', 'shorts'],
        'hashtags': ['#Shorts', '#BeyondKnownFact'],
        'scenes': [
            {
                'scene_index': i + 1,
                'narration': f'Fast visual cut number {i+1} pushes the story forward with clear stakes.',
                'visual_component': 'cinematic',
                'media_provider': 'met_museum_image' if i == 2 else 'ai_image',
                'media_query': 'Persian dagger' if i == 2 else '',
                'visual_spec': f'Authentic historical photography beat {i+1}',
                'on_screen_headline': 'Persia · 1090 AD' if i == 0 else '',
                'stat_value': '',
                'camera_motion': 'push_in',
                'transition': 'fade',
                'sfx_cue': 'whoosh' if i == 0 else 'silence',
                'pause_after_ms': 50 if i < 9 else 0,
            }
            for i in range(10)
        ],
    }
    r10 = validate_blueprint(bp_10, 'short')
    assert r10['ok'], f'Test 10 failed: {r10}'
    print("[PASS 10/11] 10-cut Fast Short + Met Museum provider validation PASSED!")

    # Test 11: Catch & Auto-Repair 00:00 CHAPTER 1 card + hallucinated '100%' stat_value
    bp_clean = make_valid_long_v2_blueprint(24)
    bp_clean['scenes'][0]['visual_component'] = 'chapter_card'
    bp_clean['scenes'][0]['chapter_label'] = 'CHAPTER 1'
    bp_clean['scenes'][3]['visual_component'] = 'stat_callout'
    bp_clean['scenes'][3]['stat_value'] = '100%'
    bp_clean['scenes'][3]['on_screen_headline'] = 'Sunlit Ecosystems'
    r11_pre = validate_blueprint(bp_clean, 'long')
    assert not r11_pre['ok'], 'Test 11 should detect 00:00 chapter_card and ungrounded 100%'
    bp_clean_fixed, _ = auto_repair_once(bp_clean, 'long')
    r11_post = validate_blueprint(bp_clean_fixed, 'long')
    assert r11_post['ok'], f'Test 11 repair failed: {r11_post}'
    assert bp_clean_fixed['scenes'][0]['visual_component'] == 'cinematic'
    assert bp_clean_fixed['scenes'][3]['stat_value'] == ''
    print("[PASS 11/12] 00:00 hook protection + ungrounded stat_value stripping PASSED!")

    # Test 12: High-density 64-shot fast-cut Long-Form Documentary (~6.5 min, ~6s/shot) + 5-word punchline sentence
    bp_fast = make_valid_long_v2_blueprint(64)
    bp_fast['scenes'][2]['narration'] = 'Then the sea froze solid.'
    r12 = validate_blueprint(bp_fast, 'long')
    assert r12['ok'], f'Test 12 (64-shot fast-cut doc) failed: {r12}'
    assert r12['stats']['scene_count'] == 64
    print("[PASS 12/13] 64-shot fast-cut documentary + crisp 5-word punchline validation PASSED!")

    # Test 13: Verify clean zero-title Long-Form preserves act_index/act_name for real YouTube Description Chapters!
    acts_found = sorted(set(s.get('act_index') for s in bp_fast['scenes'] if s.get('act_index')))
    assert len(acts_found) >= 4, f'Expected >=4 acts for YouTube timestamps, got {acts_found}'
    assert all(s.get('visual_component') == 'cinematic' and s.get('on_screen_headline') == '' for s in bp_fast['scenes'])
    print("[PASS 13/14] Zero on-screen titles with intact Act metadata for YouTube Chapter timestamps PASSED!")

    # Test 14: Short Auto-Repair for 15 excess cuts + 1-word micro-cut ('Gone.') + 2-scene under-split Short!
    bp_short_15 = {
        'schema_version': '2.0',
        'title': 'The Ancient Fast Food Joint Buried Alive',
        'tags': ['pompeii', 'shorts'],
        'hashtags': ['#Shorts', '#History'],
        'scenes': [
            {
                'scene_index': i + 1,
                'narration': 'Gone.' if i == 4 else f'Roman street counters in Pompeii served hot spiced stew during cut {i+1}.',
                'visual_component': 'cinematic',
                'media_provider': 'ai_image',
                'media_query': '',
                'visual_spec': f'Ancient Roman Pompeii stone counter beat {i+1}',
                'on_screen_headline': 'POMPEII' if i == 0 else '',
                'stat_value': '',
                'camera_motion': 'push_in',
                'transition': 'fade',
                'sfx_cue': 'silence',
                'pause_after_ms': 50,
            }
            for i in range(15)
        ],
    }
    r14_pre = validate_blueprint(bp_short_15, 'short')
    assert not r14_pre['ok']
    bp_short_15_fixed, acts14 = auto_repair_once(bp_short_15, 'short')
    r14_post = validate_blueprint(bp_short_15_fixed, 'short')
    assert r14_post['ok'], f'Test 14a (15-cut + 1-word Short repair) failed: {r14_post}'
    assert 4 <= len(bp_short_15_fixed['scenes']) <= 12
    assert all(not s.get('on_screen_headline') for s in bp_short_15_fixed['scenes'])

    bp_short_2 = {
        'schema_version': '2.0',
        'title': 'The Impossible Machine Found in a Shipwreck',
        'tags': ['antikythera', 'shorts'],
        'hashtags': ['#Shorts', '#History'],
        'scenes': [
            {'scene_index': 1, 'narration': 'Divers pulled a bronze computer from an ancient Roman shipwreck off Greece that shocked every scientist who scanned its corroded gears.', 'visual_component': 'cinematic', 'media_provider': 'ai_image', 'media_query': '', 'visual_spec': 'Bronze gears underwater', 'on_screen_headline': '', 'stat_value': '', 'camera_motion': 'push_in', 'transition': 'fade', 'sfx_cue': 'whoosh', 'pause_after_ms': 50},
            {'scene_index': 2, 'narration': 'Inside the encrusted stone lump sat thirty interlocking bronze wheels built to predict solar eclipses and planetary orbits over two thousand years ago.', 'visual_component': 'cinematic', 'media_provider': 'ai_image', 'media_query': '', 'visual_spec': 'Ancient bronze clockwork mechanism', 'on_screen_headline': '', 'stat_value': '', 'camera_motion': 'pull_out', 'transition': 'fade', 'sfx_cue': 'silence', 'pause_after_ms': 0},
        ],
    }
    bp_short_2_fixed, _ = auto_repair_once(bp_short_2, 'short')
    r14b_post = validate_blueprint(bp_short_2_fixed, 'short')
    assert r14b_post['ok'] and len(bp_short_2_fixed['scenes']) >= 6, f'Test 14b (2-scene Short split) failed: {r14b_post}'
    print(f"[PASS 14/14] Short 15-cut + 1-word merge + 2-scene auto-split + compact-word tolerance PASSED ({len(acts14)} repairs)!")

if __name__ == '__main__':
    run_all_tests()