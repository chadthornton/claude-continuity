"""Scenario tests for lib/continuity-release: bare remote + dev clone + runtime clone.

Run: python3 tests/test_release.py   (GIT=/usr/bin/git to pin a git)

Seams: CONTINUITY_RUNTIME (the clone sessions load the plugin from),
CONTINUITY_PLUGIN_CACHE (Claude Code's versioned copies) and CONTINUITY_CLAUDE
(the `claude` binary; a stub here that records calls and, like Claude Code,
copies the runtime into cache/<version> on `plugin update`).
"""
import atexit, json, os, shutil, subprocess, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RELEASE = os.path.join(ROOT, 'lib', 'continuity-release')
GIT = os.environ.get('GIT', shutil.which('git') or '/usr/bin/git')
BASE_ENV = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t',
                GIT_COMMITTER_EMAIL='t@t')
fails = []

CHANGELOG = """# Changelog

## [Unreleased]

### Fixed
- a fix worth shipping

## [0.1.0] - 2026-01-01

### Added
- first
"""

STUB = r"""#!/bin/bash
# stand-in for `claude`: log the call; `plugin update` copies the runtime into
# cache/<its version> (over any leftovers, as Claude Code does) and records it.
echo "$*" >> "$STUB_LOG"
if [ "$1 $2" = "plugin update" ]; then
  [ -n "$STUB_FAIL_UPDATE" ] && exit 1
  [ -n "$STUB_NO_DOWNGRADE" ] && exit 0
  v=$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "$CONTINUITY_RUNTIME/.claude-plugin/plugin.json" | head -1)
  mkdir -p "$CONTINUITY_PLUGIN_CACHE/$v"
  rsync -a --exclude .git "$CONTINUITY_RUNTIME/" "$CONTINUITY_PLUGIN_CACHE/$v/"
  python3 -c 'import json,sys; json.dump({"version": 2, "plugins": {"claude-continuity@claude-continuity-local": [{"version": sys.argv[1], "installPath": sys.argv[2]}]}}, open(sys.argv[3], "w"))' "$v" "$CONTINUITY_PLUGIN_CACHE/$v" "$CONTINUITY_INSTALLED"
fi
exit 0
"""


def sh(cwd, *args, env=None, check=True):
    r = subprocess.run(args, cwd=cwd, env=env or BASE_ENV, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f'{args} in {cwd}: {r.stdout}{r.stderr}')
    return r


def git(cwd, *a):
    return sh(cwd, GIT, *a).stdout.strip()


def expect(name, cond, detail=''):
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'\n     {detail}'))
    if not cond:
        fails.append(name)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w').write(text)


def set_version(repo, v, mk=None):
    write(f'{repo}/.claude-plugin/plugin.json', json.dumps({'name': 'claude-continuity', 'version': v}, indent=2) + '\n')
    write(f'{repo}/.claude-plugin/marketplace.json', json.dumps(
        {'name': 'claude-continuity-local', 'plugins': [{'name': 'claude-continuity', 'source': './',
                                                         'version': mk or v}]}, indent=2) + '\n')


def setup():
    """A released 0.1.0 (tagged, live in the runtime and cache) plus one unreleased fix on main."""
    root = os.path.realpath(tempfile.mkdtemp(prefix='rel-'))
    atexit.register(shutil.rmtree, root, True)
    remote = f'{root}/remote.git'
    git(root, 'init', '-q', '--bare', '-b', 'main', remote)
    dev = f'{root}/dev'
    git(root, 'clone', '-q', remote, dev)
    set_version(dev, '0.1.0')
    write(f'{dev}/CHANGELOG.md', CHANGELOG.replace('### Fixed\n- a fix worth shipping\n\n', ''))
    write(f'{dev}/tests/test_ok.py', 'print("PASS ok")\n')
    write(f'{dev}/skills/x/SKILL.md', 'v1\n')
    git(dev, 'add', '-A'); git(dev, 'commit', '-q', '-m', 'init')
    git(dev, 'tag', '-a', 'v0.1.0', '-m', '0.1.0'); git(dev, 'push', '-q', 'origin', 'main', 'v0.1.0')
    write(f'{dev}/CHANGELOG.md', CHANGELOG)
    write(f'{dev}/skills/x/SKILL.md', 'v2\n')
    git(dev, 'commit', '-q', '-am', 'fix'); git(dev, 'push', '-q', 'origin', 'main')
    runtime = f'{root}/runtime'
    git(root, 'clone', '-q', remote, runtime); git(runtime, 'checkout', '-q', '--detach', 'v0.1.0')
    cache = f'{root}/cache'
    shutil.copytree(runtime, f'{cache}/0.1.0', ignore=shutil.ignore_patterns('.git'))
    write(f'{cache}/0.1.0/.orphaned_at', '1')   # leftovers an old cache folder really holds
    json.dump({'version': 2, 'plugins': {'claude-continuity@claude-continuity-local': [
        {'version': '0.1.0', 'installPath': f'{cache}/0.1.0'}]}}, open(f'{root}/installed.json', 'w'))
    stub = f'{root}/claude'
    write(stub, STUB); os.chmod(stub, 0o755)
    return dict(root=root, remote=remote, dev=dev, runtime=runtime, cache=cache, stub=stub,
                log=f'{root}/claude.log', installed=f'{root}/installed.json')


def run(fx, *args, cwd=None, **extra):
    env = dict(BASE_ENV, CONTINUITY_RUNTIME=fx['runtime'], CONTINUITY_PLUGIN_CACHE=fx['cache'],
               CONTINUITY_CLAUDE=fx['stub'], CONTINUITY_INSTALLED=fx['installed'], STUB_LOG=fx['log'],
               CONTINUITY_PUBLISH='')
    env.update(extra)
    r = sh(cwd or fx['dev'], RELEASE, *args, env=env, check=False)
    return r.returncode, r.stdout + r.stderr


def remote_tags(fx):
    return git(fx['remote'], 'tag')


def runtime_at(fx):
    return git(fx['runtime'], 'describe', '--tags', '--exact-match', 'HEAD') if sh(
        fx['runtime'], GIT, 'describe', '--tags', '--exact-match', 'HEAD', check=False).returncode == 0 else git(
        fx['runtime'], 'rev-parse', '--short', 'HEAD')


def untouched(name, fx, code, out):
    """A refusal: non-zero, nothing tagged, nothing pushed, runtime and claude left alone."""
    expect(f'{name}: exits non-zero', code != 0, out)
    expect(f'{name}: no new tag on the remote', remote_tags(fx) == 'v0.1.0', remote_tags(fx))
    expect(f'{name}: runtime still at v0.1.0', runtime_at(fx) == 'v0.1.0', runtime_at(fx))
    expect(f'{name}: claude never called', not os.path.exists(fx['log']), out)


# ── refusals ────────────────────────────────────────────────────────────────
fx = setup()
write(f"{fx['dev']}/skills/x/SKILL.md", 'edited, not committed\n')
code, out = run(fx, '0.2.0')
untouched('uncommitted change', fx, code, out)
expect('uncommitted change: says why', 'uncommitted' in out, out)

fx = setup()
git(fx['dev'], 'commit', '-q', '--allow-empty', '-m', 'local only')
code, out = run(fx, '0.2.0')
untouched('HEAD ahead of origin/main', fx, code, out)
expect('HEAD ahead of origin/main: says why', 'origin/main' in out, out)

fx = setup()
other = f"{fx['root']}/other"
git(fx['root'], 'clone', '-q', fx['remote'], other)
git(other, 'commit', '-q', '--allow-empty', '-m', 'someone else'); git(other, 'push', '-q', 'origin', 'main')
code, out = run(fx, '0.2.0')
untouched('HEAD behind origin/main', fx, code, out)

fx = setup()
write(f"{fx['dev']}/tests/test_bad.py", 'print("FAILED: none")\nraise SystemExit(1)\n')
write(f"{fx['dev']}/tests/test_good.py", 'print("FAIL looks bad but exits 0")\n')
git(fx['dev'], 'add', '-A'); git(fx['dev'], 'commit', '-q', '-m', 'tests'); git(fx['dev'], 'push', '-q', 'origin', 'main')
code, out = run(fx, '0.2.0')
untouched('a test file exits non-zero', fx, code, out)
expect('a test file exits non-zero: names it', 'test_bad.py' in out, out)
expect('a test file exits non-zero: judged by exit code, not text', 'test_good.py' not in out, out)

fx = setup()
set_version(fx['dev'], '0.1.0', mk='0.0.9')
git(fx['dev'], 'commit', '-q', '-am', 'drift'); git(fx['dev'], 'push', '-q', 'origin', 'main')
code, out = run(fx, '0.2.0')
untouched('plugin.json and marketplace.json disagree', fx, code, out)
expect('versions disagree: names both', '0.1.0' in out and '0.0.9' in out, out)

fx = setup()
code, out = run(fx, '0.1.0')
untouched('version not newer than the current one', fx, code, out)
expect('version not newer: says why', 'newer' in out, out)

fx = setup()
write(f"{fx['dev']}/CHANGELOG.md", CHANGELOG.replace('### Fixed\n- a fix worth shipping\n\n', ''))
git(fx['dev'], 'commit', '-q', '-am', 'empty unreleased'); git(fx['dev'], 'push', '-q', 'origin', 'main')
code, out = run(fx, '0.2.0')
untouched('nothing under [Unreleased]', fx, code, out)
expect('nothing under [Unreleased]: says why', 'Unreleased' in out, out)

fx = setup()
code, out = run(fx, 'banana')
untouched('not a version', fx, code, out)

fx = setup()
code, out = run(fx, '0.2.08')
untouched('a version part with a leading zero', fx, code, out)

fx = setup()
write(f"{fx['runtime']}/skills/x/SKILL.md", 'runtime edit before a release')
code, out = run(fx, '0.2.0')
untouched('runtime clone has local edits', fx, code, out)
expect('runtime clone has local edits: says so, before releasing', 'local edits' in out and 'RELEASED' not in out, out)

fx = setup()
code, out = run(fx, '0.2.0', CONTINUITY_CLAUDE='')
untouched('no claude binary', fx, code, out)

fx = setup()
write(f"{fx['dev']}/CHANGELOG.md", CHANGELOG.replace('## [Unreleased]', '## [Unreleased] '))
git(fx['dev'], 'commit', '-q', '-am', 'trailing space'); git(fx['dev'], 'push', '-q', 'origin', 'main')
code, out = run(fx, '0.2.0')
untouched('[Unreleased] heading the bump cannot find', fx, code, out)
expect('[Unreleased] heading the bump cannot find: versions left as they were',
       json.load(open(f"{fx['dev']}/.claude-plugin/plugin.json"))['version'] == '0.1.0', out)

# ── a release ───────────────────────────────────────────────────────────────
fx = setup()
code, out = run(fx, '0.2.0')
expect('release: exits 0', code == 0, out)
expect('release: v0.2.0 on the remote', 'v0.2.0' in remote_tags(fx).split(), remote_tags(fx))
tagged = git(fx['remote'], 'rev-parse', 'v0.2.0^{commit}')
expect('release: the tag is origin/main', tagged == git(fx['remote'], 'rev-parse', 'main'), out)
pj = json.loads(git(fx['remote'], 'show', 'v0.2.0:.claude-plugin/plugin.json'))
mj = json.loads(git(fx['remote'], 'show', 'v0.2.0:.claude-plugin/marketplace.json'))
cl = git(fx['remote'], 'show', 'v0.2.0:CHANGELOG.md')
expect('release: plugin.json says 0.2.0', pj['version'] == '0.2.0', pj)
expect('release: marketplace.json says 0.2.0', mj['plugins'][0]['version'] == '0.2.0', mj)
expect('release: CHANGELOG heads the entries with 0.2.0 under an empty [Unreleased]',
       '## [Unreleased]\n\n## [0.2.0] - ' in cl and cl.index('## [0.2.0]') < cl.index('a fix worth shipping') < cl.index('## [0.1.0]'), cl)
expect('release: runtime clone at v0.2.0', runtime_at(fx) == 'v0.2.0', runtime_at(fx))
expect('release: cache holds 0.2.0 with the fix', open(f"{fx['cache']}/0.2.0/skills/x/SKILL.md").read() == 'v2\n', os.listdir(fx['cache']))
calls = open(fx['log']).read().splitlines()
expect('release: refreshed marketplace, then plugin',
       calls == ['plugin marketplace update claude-continuity-local', 'plugin update claude-continuity@claude-continuity-local'], calls)
expect('release: says it verified', 'VERIFIED' in out, out)

code, out = run(fx, '0.2.0')
expect('same version again: refused', code != 0 and remote_tags(fx).split() == ['v0.1.0', 'v0.2.0'], out)

# ── publishing the public copy after a release ──────────────────────────────
# stub repo-publish: logs its args; PUB_FAIL_DRY / PUB_FAIL_SYNC make that call fail
PUB_STUB = """#!/bin/bash
echo "$*" >> "$PUB_LOG"
case "$*" in *--sync*) [ -z "${PUB_FAIL_SYNC:-}" ] ;; *) [ -z "${PUB_FAIL_DRY:-}" ] ;; esac
"""
def pub_fx():
    fx = setup()
    fx['pub'] = f"{fx['root']}/repo-publish"; write(fx['pub'], PUB_STUB); os.chmod(fx['pub'], 0o755)
    fx['pub_log'] = f"{fx['root']}/pub.log"
    return fx
def pub_calls(fx):
    return open(fx['pub_log']).read().splitlines() if os.path.exists(fx['pub_log']) else []

fx = pub_fx()
code, out = run(fx, '0.2.0', CONTINUITY_PUBLISH=fx['pub'], PUB_LOG=fx['pub_log'])
expect('publish: release exits 0', code == 0, out)
expect('publish: a dry run of origin/main first, then a sync of the release tag',
       pub_calls(fx) == [f"{fx['dev']} claude-continuity",
                         f"{fx['dev']} claude-continuity --ref v0.2.0 --sync"], pub_calls(fx))
expect('publish: says PUBLISHED', 'PUBLISHED' in out, out)

fx = pub_fx()
code, out = run(fx, '0.2.0', CONTINUITY_PUBLISH=fx['pub'], PUB_LOG=fx['pub_log'], PUB_FAIL_DRY='1')
untouched('publish dry run fails', fx, code, out)
expect('publish dry run fails: says why', 'repo-publish' in out, out)

fx = pub_fx()
code, out = run(fx, '0.2.0', CONTINUITY_PUBLISH=fx['pub'], PUB_LOG=fx['pub_log'], PUB_FAIL_SYNC='1')
expect('publish sync fails: exit 3, not a failed release', code == 3, (code, out))
expect('publish sync fails: the release still stands', 'v0.2.0' in remote_tags(fx).split() and runtime_at(fx) == 'v0.2.0', out)
expect('publish sync fails: NOT PUBLISHED with the retry command',
       'NOT PUBLISHED' in out and f"'{fx['dev']}' claude-continuity --ref v0.2.0 --sync" in out and '\nPUBLISHED' not in out, out)

fx = pub_fx()
code, out = run(fx, '0.2.0', STUB_FAIL_UPDATE='1', CONTINUITY_PUBLISH=fx['pub'], PUB_LOG=fx['pub_log'])
expect('go-live fails: the public copy was still synced', any('--sync' in c for c in pub_calls(fx)), (pub_calls(fx), out))

fx = setup()
env_path = '/usr/bin:/bin:/usr/sbin:/sbin:' + os.path.dirname(GIT)
code, out = run(fx, '0.2.0', CONTINUITY_PUBLISH_REQUIRED='1', PATH=env_path)
# run() sets CONTINUITY_PUBLISH=''; required + nothing to publish with must refuse
untouched('publish required, repo-publish missing', fx, code, out)

fx = setup()
code, out = run(fx, '0.2.0')
expect('publish not required and off: release exits 0 without publishing', code == 0 and 'PUBLISHED' not in out, out)

# ── the update leaves a stale cache: reported, not called done ──────────────
fx = setup()
code, out = run(fx, '0.2.0', STUB_FAIL_UPDATE='1')
expect('plugin update fails: exits non-zero', code != 0, out)
expect('plugin update fails: no VERIFIED', 'VERIFIED' not in out, out)
expect('plugin update fails: says where the runtime clone is', 'v0.2.0' in out and 'plugin update' in out, out)

# ── rollback ────────────────────────────────────────────────────────────────
fx = setup()
run(fx, '0.2.0')
open(fx['log'], 'w').close()
code, out = run(fx, '--rollback', 'v0.1.0', cwd=fx['root'])
expect('rollback: exits 0', code == 0, out)
expect('rollback: runtime clone back at v0.1.0', runtime_at(fx) == 'v0.1.0', runtime_at(fx))
expect('rollback: Claude Code records 0.1.0', json.load(open(fx['installed']))['plugins']['claude-continuity@claude-continuity-local'][0]['version'] == '0.1.0', out)
expect('rollback: cache 0.1.0 matches it (its leftovers ignored)', open(f"{fx['cache']}/0.1.0/skills/x/SKILL.md").read() == 'v1\n', out)
expect('rollback: refreshed the plugin', 'plugin update claude-continuity@claude-continuity-local' in open(fx['log']).read(), out)
expect('rollback: no new tag or commit', remote_tags(fx).split() == ['v0.1.0', 'v0.2.0'], remote_tags(fx))

code, out = run(fx, '--rollback', 'v9.9.9', cwd=fx['root'])
expect('rollback to a missing tag: says so', 'no tag' in out, out)
expect('rollback to a missing tag: refused, runtime untouched', code != 0 and runtime_at(fx) == 'v0.1.0', out)

fx = setup()
run(fx, '0.2.0')
code, out = run(fx, '--rollback', 'v0.1.0', cwd=fx['root'], STUB_NO_DOWNGRADE='1')
expect("plugin update won't downgrade: not VERIFIED, says what's recorded", code != 0 and 'VERIFIED' not in out and '0.2.0' in out, out)

fx = setup()
write(f"{fx['runtime']}/skills/x/SKILL.md", 'hand edit in the runtime\n')
code, out = run(fx, '--rollback', 'v0.1.0', cwd=fx['root'])
expect('runtime clone with local edits: not moved, edit kept', code != 0 and open(f"{fx['runtime']}/skills/x/SKILL.md").read() == 'hand edit in the runtime\n', out)

print()
print('FAILED: ' + (', '.join(fails) if fails else 'none'))
raise SystemExit(1 if fails else 0)
