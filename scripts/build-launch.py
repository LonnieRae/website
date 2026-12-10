#!/usr/bin/env python3
"""Render the launch pages without replacing the maintained wallet guides."""
from pathlib import Path
import argparse
import copy
import hashlib
import json
import re
import sys

PUBLIC = ('index', 'guides', 'updates', 'technical', 'architecture', 'vaults',
          'roadmap', 'privacy', 'lean-native', 'source', '404')
RENAMES = {'architecture.html': 'wallet-architecture.html',
           'vaults.html': 'protection.html', 'roadmap.html': 'whats-next.html',
           'privacy.html': 'privacy-guide.html'}
INCLUDES = {'phone': 'components/phone.fragment.html',
            'site-header': 'components/site-header.html',
            'site-footer': 'components/site-footer.html',
            'styles': 'styles.css', 'choreography': 'choreography.css',
            'art-direction': 'art-direction.css', 'hardware-3d': 'hardware-3d.js',
            'script': 'script.js', 'motion-loader': 'motion-loader.js',
            'quantum-lock': 'quantum-lock.js',
            'dot-field': 'dot-field.js', 'studio-light-css': 'studio-light.css',
            'studio-light-js': 'studio-light.js',
            'engineering-universe': 'engineering-universe.js',
            'accent-palettes-css': 'accent-palettes.css',
            'accent-palettes-js': 'accent-palettes.js', 'device': 'device.js',
            'native-screens': 'native-screens.js',
            'native-screens-css': 'native-screens.css', 'pages': 'pages.css',
            'guides-css': 'guides.css', 'editorial': 'editorial.css',
            'site-shell': 'site-shell.css', 'pages-js': 'pages.js'}

def native_screens(root, manifest=None):
    """Use the already verified journey media at build time; retain each missing fallback.

    build-site validates every file against journey-provenance.json before calling
    this function. No browser fetch, new downloader, workflow or app dependency.
    Require a complete light/dark pair from the same run for each slot. Legacy
    single-appearance or incomplete media retains that slot's reviewed local pair.
    """
    sources = json.loads((root / 'site/native-screen-map.json').read_text())
    sources = copy.deepcopy(sources)
    if manifest is not None:
        if (manifest.get('version') != 2 or manifest.get('result') != 'passed'
                or manifest.get('branch') != 'main'
                or not re.fullmatch(r'https://github.com/winnowwallet/winnow-lean/actions/runs/\d+(/attempts/\d+)?', manifest.get('run_url', ''))):
            raise ValueError('launch images require verified official main journey media')
        shots = {shot['name']: shot for shot in manifest['screenshots']}
        for key, source in sources.items():
            selection = source['ciCapture']
            names = {style: selection['name'] + '-' + style for style in ('dark', 'light')}
            pair = {style: shots.get(name) for style, name in names.items()}
            if any(shot is None or shot.get('test') != selection['test']
                   or (shot['width'], shot['height']) != (1206, 2622) for shot in pair.values()):
                print(f'launch images: {key}: no matching appearance pair; retaining local images', file=sys.stderr)
                continue
            source['nativeCapture'] = {
                style: f"screenshots/{names[style]}.png?v={shot['sha256'][:16]}"
                for style, shot in pair.items()}
            source['title'] = selection['title']
            print(f"launch images: {key}: {selection['name']} ({manifest['source_sha'][:12]})", file=sys.stderr)
    for source in sources.values():
        source.pop('ciCapture')
    revision = ('ci-' + manifest['source_sha'] if manifest else
                'bundled-' + hashlib.sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest()[:16])
    script = (root / 'site/src/native-screens.js').read_text()
    return script.replace('/*NATIVE-SOURCE-DATA*/', json.dumps(sources).replace('<', '\\u003c')).replace(
        '/*NATIVE-SOURCE-REVISION*/', json.dumps(revision))


def render(root, manifest=None):
    src = root / 'site/src'
    pages = {}
    screens = native_screens(root, manifest)
    paths = [src / (name + '.html') for name in PUBLIC] + sorted((src / 'blog').rglob('*.html'))
    for path in paths:
        text = path.read_text()
        for name, source in INCLUDES.items():
            included = screens if name == 'native-screens' else (src / source).read_text()
            text = text.replace('<!--INCLUDE:' + name + '-->', included)
            text = text.replace('/*INCLUDE:' + name + '*/', included)
        text = text.replace('</head>', '<style>' + (src/'mobile.css').read_text() + '</style></head>')
        text = re.sub(r'<!--REVIEW-ONLY:START-->.*?<!--REVIEW-ONLY:END-->', '', text, flags=re.S)
        text = text.replace('<!--MOTION-CONTROL-->', '<button id="site-motion-toggle" aria-pressed="false">Pause motion</button>' if path.name == 'index.html' and path.parent == src else '')
        text = re.sub(r'<meta name="robots" content="noindex,nofollow">', '', text)
        if path.name == 'roadmap.html':
            text = re.sub(r'<nav class="roadmap-options".*?</nav><p class="option-description">.*?</p>', '', text, flags=re.S)
        # Original guide and policy URLs stay intact. Our introductory pages have
        # distinct names; absolute links to the maintained guides are unchanged.
        for old, new in RENAMES.items():
            text = text.replace('href="' + old, 'href="' + new)
        relative = path.relative_to(src)
        if relative.parts[0] == 'blog':
            prefix = '../' * (len(relative.parts) - 1)
            text = re.sub(r'\b(href|src)="(?!https?:|data:|mailto:|#|/)([^"]+)"', lambda m: m[1]+'="'+prefix+m[2]+'"', text)
            text = text.replace("url('assets/", "url('"+prefix+"assets/").replace('url(assets/', 'url('+prefix+'assets/')
        assert 'INCLUDE:' not in text, path
        pages[RENAMES.get(str(relative), str(relative))] = text
    pages['blog/feed.xml'] = (src/'blog/feed.xml').read_text()
    return pages

def build(root, check=False):
    for name, text in render(root).items():
        output = root / 'docs' / name
        if check:
            if not output.exists() or output.read_text() != text:
                raise SystemExit(f'{name} is stale; run scripts/build-site')
        else:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(text)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    build(args.root, args.check)
