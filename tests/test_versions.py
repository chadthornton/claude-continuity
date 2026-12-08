"""The plugin's version is written in three places; they must agree.

Run: python3 tests/test_versions.py

plugin.json, marketplace.json's plugin entry and the newest released CHANGELOG
heading change together, only through lib/continuity-release.
"""
import json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
plugin = json.load(open(f'{ROOT}/.claude-plugin/plugin.json'))['version']
market = json.load(open(f'{ROOT}/.claude-plugin/marketplace.json'))['plugins'][0]['version']
m = re.search(r'^## \[(\d+\.\d+\.\d+)\]', open(f'{ROOT}/CHANGELOG.md').read(), re.M)
changelog = m.group(1) if m else None
ok = plugin == market == changelog
print(('PASS' if ok else 'FAIL') + f' versions agree: plugin.json {plugin}, marketplace.json {market}, CHANGELOG {changelog}')
print('FAILED: ' + ('none' if ok else 'versions agree'))
raise SystemExit(0 if ok else 1)
