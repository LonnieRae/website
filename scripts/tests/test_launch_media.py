"""The homepage selects real, verified CI captures without fabricating variants."""
import copy
import json
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[2]
launch = runpy.run_path(str(ROOT / 'scripts/build-launch.py'))
MAPPING = json.loads((ROOT / 'site/native-screen-map.json').read_text())


def sources(script):
    return json.loads(script.split('const sources = ', 1)[1].split(';', 1)[0])


class LaunchMediaTests(unittest.TestCase):
    def manifest(self):
        return {'version': 2, 'branch': 'main', 'result': 'passed',
                'source_sha': 'a' * 40,
                'run_url': 'https://github.com/winnowwallet/winnow-lean/actions/runs/42',
                'screenshots': [dict(name=s['ciCapture']['name'] + '-' + style, test=s['ciCapture']['test'],
                                     width=1206, height=2622, sha256='b' * 64)
                                for s in MAPPING.values() for style in ('dark', 'light')]}

    def test_published_lean_run_selects_seven_pairs(self):
        # Independent of the site map. Names and test groups from winnow-lean
        # run 48996903891, commit a722c5690ca2a0bacbf80c8c18b01df2a461660e.
        groups = {
            'testWalletPaymentsAndPrivacy': {
                'home': '02-home-funded', 'review': '03-send-review',
                'network': '11-settings-census', 'backup': '13-icloud-sheet'},
            'testMultisigAccountsAndRecovery': {
                'people': '22-multisig-collect', 'recovery': '23-multisig-recovered'},
            'testLedgerOnboardingSpendAndFirmware': {'hardware': '30-ledger-nearby'},
        }
        manifest = self.manifest()
        manifest['screenshots'] = [
            dict(name=name + suffix, test=test, width=1206, height=2622, sha256=digest * 64)
            for test, group in groups.items() for name in group.values()
            for suffix, digest in [('', 'a'), ('-dark', 'b')]]
        rendered = sources(launch['native_screens'](ROOT, manifest))
        for group in groups.values():
            for key, name in group.items():
                self.assertEqual(rendered[key]['nativeCapture'], {
                    'light': f'screenshots/{name}.png?v=' + 'a' * 16,
                    'dark': f'screenshots/{name}-dark.png?v=' + 'b' * 16})
        self.assertEqual(rendered['trustee']['nativeCapture'], MAPPING['trustee']['nativeCapture'])

    def test_eight_sections_use_their_distinct_named_capture(self):
        rendered = sources(launch['native_screens'](ROOT, self.manifest()))
        self.assertEqual(len(rendered), 8)
        self.assertEqual(len({s['nativeCapture']['dark'] for s in rendered.values()}), 8)
        for key, source in rendered.items():
            self.assertEqual(source['nativeCapture']['dark'],
                             'screenshots/' + MAPPING[key]['ciCapture']['name'] + '-dark.png?v=' + 'b' * 16)

    def test_each_theme_uses_its_own_native_capture(self):
        for source in sources(launch['native_screens'](ROOT, self.manifest())).values():
            self.assertNotEqual(source['nativeCapture']['dark'], source['nativeCapture']['light'])
            self.assertIn('-dark.png?', source['nativeCapture']['dark'])
            self.assertIn('-light.png?', source['nativeCapture']['light'])

    def test_no_manifest_keeps_all_local_variants(self):
        rendered = sources(launch['native_screens'](ROOT))
        for key in MAPPING:
            self.assertEqual(rendered[key]['nativeCapture'], MAPPING[key]['nativeCapture'])

    def test_missing_capture_only_retains_its_own_fallback(self):
        manifest = self.manifest()
        manifest['screenshots'] = [s for s in manifest['screenshots']
                                   if s['name'] != MAPPING['backup']['ciCapture']['name'] + '-light']
        rendered = sources(launch['native_screens'](ROOT, manifest))
        self.assertEqual(rendered['backup']['nativeCapture'], MAPPING['backup']['nativeCapture'])
        self.assertTrue(rendered['home']['nativeCapture']['dark'].startswith('screenshots/'))

    def test_wrong_test_or_device_shape_cannot_replace_the_reviewed_frame(self):
        for change in ({'test': 'testUnrelated'}, {'width': 640, 'height': 640}):
            manifest = self.manifest()
            manifest['screenshots'][0].update(change)
            rendered = sources(launch['native_screens'](ROOT, manifest))
            self.assertEqual(rendered['home']['nativeCapture'], MAPPING['home']['nativeCapture'])

    def test_fork_failed_run_or_non_main_cannot_supply_homepage_images(self):
        for change in ({'branch': 'proposal'}, {'result': 'failed'},
                       {'run_url': 'https://github.com/elsewhere/app/actions/runs/42'}):
            manifest = self.manifest()
            manifest.update(change)
            with self.assertRaises(ValueError):
                launch['native_screens'](ROOT, manifest)

    def test_legacy_unsuffixed_images_do_not_masquerade_as_both_themes(self):
        manifest = self.manifest()
        manifest['screenshots'] = [dict(s, name=s['name'].removesuffix('-dark'))
                                   for s in manifest['screenshots'] if s['name'].endswith('-dark')]
        rendered = sources(launch['native_screens'](ROOT, manifest))
        for key in MAPPING:
            self.assertEqual(rendered[key]['nativeCapture'], MAPPING[key]['nativeCapture'])

    def test_invalid_light_member_rejects_the_entire_pair(self):
        manifest = self.manifest()
        manifest['screenshots'][1]['test'] = 'testUnrelated'
        rendered = sources(launch['native_screens'](ROOT, manifest))
        self.assertEqual(rendered['home']['nativeCapture'], MAPPING['home']['nativeCapture'])

    def test_content_hash_changes_the_image_url(self):
        manifest = self.manifest()
        first = sources(launch['native_screens'](ROOT, manifest))['home']['nativeCapture']['dark']
        manifest['screenshots'][0]['sha256'] = 'c' * 64
        second = sources(launch['native_screens'](ROOT, manifest))['home']['nativeCapture']['dark']
        self.assertNotEqual(first, second)


class LaunchEvidenceTests(unittest.TestCase):
    def test_bundled_record_is_identified_as_archived(self):
        html = launch['render'](ROOT)['index.html']
        self.assertIn('This archived run', html)
        self.assertIn('RECORDED APP TESTS', html)
        self.assertNotIn('The screens above come from the newest run', html)
        self.assertEqual(html.count('id="checked"'), 1)

    def test_supplied_run_drives_evidence_and_escapes_displayed_metadata(self):
        manifest = json.loads((ROOT / 'docs/assets/journey-provenance.json').read_text())
        manifest['device']['name'] = '<script>device</script>'
        manifest['normalized_at'] = '2026-12-08T12:00:00+00:00'
        html = launch['render'](ROOT, manifest)['index.html']
        self.assertIn('2026-12-08', html)
        self.assertIn('&lt;script&gt;device&lt;/script&gt;', html)
        self.assertNotIn('<script>device</script>', html)
        self.assertNotIn('This archived run', html)
        self.assertIn(manifest['run_url'], html)
        for test in manifest['tests']:
            self.assertIn(test['name'], html)

    def test_summary_counts_follow_the_supplied_record(self):
        manifest = json.loads((ROOT / 'docs/assets/journey-provenance.json').read_text())
        manifest['tests'] = manifest['tests'][:2]
        manifest['screenshots'] = manifest['screenshots'][:3]
        html = launch['launch_evidence'](ROOT, manifest)
        self.assertIn('<strong>2<span> / 2</span></strong>', html)
        self.assertIn('<strong>3</strong><span>recorded screens</span>', html)


class SharedShellTests(unittest.TestCase):
    def test_nested_page_uses_shared_icons_and_preserves_other_head_links(self):
        page = '<html><head><link rel="icon" href="data:old"><link rel="apple-touch-icon" href="old.png"><link rel="canonical" href="https://winnowwallet.com/research/"></head><body></body></html>'
        html = launch['shared_shell'](ROOT, page, 'research/index.html')
        self.assertNotIn('data:old', html)
        self.assertEqual(html.count('rel="icon"'), 2)
        self.assertIn('../assets/favicon.svg?v=winnow-20261210', html)
        self.assertIn('rel="canonical" href="https://winnowwallet.com/research/"', html)
        self.assertEqual(html, launch['shared_shell'](ROOT, html, 'research/index.html'))

    def test_recording_poster_and_labels_follow_the_actual_media(self):
        builder = runpy.run_path(str(ROOT / 'scripts/build-site'))
        bundled = launch['launch_recording'](builder['reference_media']())
        self.assertIn('poster="screenshots/56-home-beginner.png"', bundled)
        self.assertIn('Private signet · earlier Swift app', bundled)
        manifest = {'network': 'regtest', 'screenshots': [
            dict(name=name, width=1206, height=2622) for name in ('01-receive', '05-home-after-send')]}
        current = launch['launch_recording'](builder['ci_media'](manifest, {}))
        self.assertIn('poster="screenshots/05-home-after-send.png"', current)
        self.assertIn('Private regtest · recorded by CI', current)
        self.assertNotIn('Swift', current)
        for dialog in (bundled, current):
            self.assertIn('src="videos/wallet-journey.mp4"', dialog)
            self.assertIn('href="recording.html"', dialog)

    def test_error_page_keeps_fragments_local_at_any_depth(self):
        page = launch['render'](ROOT)['404.html']
        self.assertNotIn('<base ', page)
        self.assertIn('href="#main">Skip to content', page)
        self.assertIn('href="#top">Back to top', page)
        self.assertIn('id="top"', page)
        self.assertIn('src="/site-menu.js"', page)
        self.assertIn('href="/blog/index.html"', page)

    def test_shared_navigation_script_on_all_shells(self):
        pages = launch['render'](ROOT)
        pages['vaults.html'] = launch['shared_shell'](ROOT, (ROOT / 'docs/vaults.html').read_text(), 'vaults.html')
        for name, html in pages.items():
            if 'class="site-menu"' in html:
                self.assertEqual(html.count('site-menu.js" defer'), 1, name)
        self.assertIn('winnow-lockup-orange-paper.svg', pages['vaults.html'])
        self.assertIn('prefers-color-scheme: dark', pages['vaults.html'])

    def test_preserves_guide_content_and_refreshes_without_duplicate_styles(self):
        guide = '<html><head></head><body class="embedded"><header>Old navigation</header><main id="main"><h1>Guide</h1><p>Original content and <code>code</code>.</p></main><footer>Old footer</footer></body></html>'
        first = launch['shared_shell'](ROOT, guide, 'guide.html')
        self.assertIn('<main id="main"><h1>Guide</h1><p>Original content and <code>code</code>.</p></main>', first)
        self.assertIn('class="subpage embedded"', first)
        self.assertEqual(first, launch['shared_shell'](ROOT, first, 'guide.html'))
        self.assertEqual(first.count('data-shared-shell'), 1)
        self.assertIn('Network health', first)
        self.assertIn('Get Winnow', first)


if __name__ == '__main__':
    unittest.main()
