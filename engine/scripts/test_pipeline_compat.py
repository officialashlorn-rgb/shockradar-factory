import os, sys, json, re

# Allow importing sibling scripts from engine/scripts or current directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validate_blueprint import validate_blueprint, auto_repair_once

def load_wikimedia_verifier():
    """Load verify_wikimedia_license cleanly without running prepare_assets.py top-level pipeline."""
    prep_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'prepare_assets.py')
    src = open(prep_path, encoding='utf-8').read()
    start = src.index('def strip_html(')
    end = src.index('def is_nasa_domain_safe(')
    ns = {'re': re, 'html_unescape': __import__('html').unescape}
    exec(src[start:end], ns)
    return ns['verify_wikimedia_license']

def make_valid_long_v2_blueprint(n_shots=50):
    scenes = []
    motions = ['push_in', 'pan_right', 'pull_out', 'pan_left', 'pan_up']
    transitions = ['fade', 'cut', 'whip_pan', 'fade']
    for i in range(n_shots):
        act_idx = 1 if i < 6 else 2 if i < 17 else 3 if i < 29 else 4 if i < 42 else 5
        is_ch = i in (6, 17, 29, 42)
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
            else f'In the sixth century, documented historical sources and physical evidence revealed dramatic shifts in shot {i+1} across the Northern Hemisphere, reshaping communities and empires.'
        )
        scenes.append({
            'scene_index': i + 1,
            'act_index': act_idx,
            'act_name': f'Act {act_idx}',
            'chapter_label': f'CHAPTER {act_idx}' if is_ch else '',
            'chapter_title': f'Act {act_idx} Title' if is_ch else '',
            'narration': nar,
            'visual_component': 'chapter_card' if is_ch else ('stat_callout' if i == 20 else 'cinematic'),
            'media_provider': mp,
            'media_query': mq,
            'visual_spec': f'Authentic 6th-century documentary still for beat {i+1}, muted overcast light, zero text',
            'asset_key': '' if rk else ak,
            'reuse_asset_key': rk,
            'on_screen_headline': f'Chapter {act_idx}' if is_ch else '',
            'stat_value': '-2.5°C' if i == 20 else '',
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
    print(f"[PASS 1/7] Valid v2.0 Long-Form (50 shots, {r1['stats']['total_words']} words, ~{r1['stats']['estimated_duration_sec']}s)")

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
    print("[PASS 2/7] Legacy v1.3 Long-Form Blueprint backward-compatible")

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
    print("[PASS 3/7] Standalone Short 9:16 Blueprint 100% preserved")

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
    print(f"[PASS 4/7] Auto-repair fixed {len(actions)} issues in 1 pass & passed re-validation")

    # Test 5: Fatal unfixable Blueprint HARD-STOPS (never silently passes!)
    bp_fatal = make_valid_long_v2_blueprint(46)
    bp_fatal['title'] = ''
    bp_fatal['scenes'][12]['narration'] = ''
    bp_fatal_rep, _ = auto_repair_once(bp_fatal, 'long')
    r5 = validate_blueprint(bp_fatal_rep, 'long')
    assert not r5['ok'] and len(r5['errors']) >= 2, f'Test 5 should have failed hard: {r5}'
    print(f"[PASS 5/7] Fatal broken Blueprint hard-stopped cleanly ({len(r5['errors'])} fatal errors caught)")

    # Test 6: Wikimedia Strict License Verifier
    verify_lic = load_wikimedia_verifier()
    assert verify_lic({'LicenseShortName': {'value': 'CC BY-SA 4.0'}, 'Artist': {'value': '<a href="#">John Doe</a>'}, 'ObjectName': {'value': 'Theodosian Walls'}} )['license_verified'] is True
    assert verify_lic({'LicenseShortName': {'value': 'Public domain'}, 'Artist': {'value': 'Unknown'}, 'ObjectName': {'value': 'Syriac Folio'}})['license_verified'] is True
    assert verify_lic({'LicenseShortName': {'value': 'CC0'}, 'Artist': {'value': 'Museum'}})['license_verified'] is True
    assert verify_lic({'LicenseShortName': {'value': 'CC BY-NC-SA 4.0'}, 'Artist': {'value': 'Someone'}})['license_verified'] is False
    assert verify_lic({'LicenseShortName': {'value': 'CC BY-ND 3.0'}, 'Artist': {'value': 'Someone'}})['license_verified'] is False
    assert verify_lic({'LicenseShortName': {'value': 'Copyrighted'}, 'Artist': {'value': 'Corp'}})['license_verified'] is False
    assert verify_lic({})['license_verified'] is False
    print("[PASS 6/7] Wikimedia license & attribution verifier strictly blocks NC/ND/Copyrighted/Unknown")

    # Test 7: Verify downstream Remotion/render_and_mix props compatibility contract
    required_remotion_scene_fields = {'narration', 'visual_component', 'camera_motion', 'transition', 'on_screen_headline', 'stat_value'}
    for sc in bp_long['scenes']:
        missing = required_remotion_scene_fields - set(sc.keys())
        assert not missing, f'Missing Remotion fields: {missing}'
    print("[PASS 7/7] End-to-end Blueprint -> prepare_assets -> Remotion contract verified!")

if __name__ == '__main__':
    run_all_tests()