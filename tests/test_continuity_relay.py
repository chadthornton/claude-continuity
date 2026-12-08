"""Scenario tests for continuity-relay: bare remote + clone + worktree + fake agent-spawn.

The fake agent-spawn looks at origin's default branch at the moment it is
called: a relayed agent starts from there, so its owner line and handoff must
already be on it (agent-tools notification-history-1, 2026-12-08).

Run: python3 tests/test_continuity_relay.py
"""
import os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RELAY = os.path.join(ROOT, 'skills', 'relay', 'continuity-relay')
GIT = shutil.which('git') or '/usr/bin/git'
fails = []

FAKE_SPAWN = r'''#!/bin/sh
d="$(dirname "$0")/.."
name="$1"
board=$(git --git-dir="$d/remote.git" show master:.continuity/feature-status.yml 2>/dev/null)
case "$board" in *"owner: $name"*) b=board-ok ;; *) b=board-missing ;; esac
git --git-dir="$d/remote.git" show master:.continuity/handoffs/widgets.md 2>/dev/null | grep -q "switch -c $name-step-" && h=handoff-ok || h=handoff-missing
head=$(git symbolic-ref -q --short HEAD || echo detached)
echo "agent-spawn $* | $b $h | head=$head" >> "$d/spawn.log"
if [ -f "$d/spawn-fail" ] && grep -qxF "$name" "$d/spawn-fail"; then
  echo "x Agent '$name' didn't start"
  echo "  Open it: in a new terminal tab, run: wt $name -- /startup"
  exit 1
fi
echo "ok Agent '$name' started."
echo "  Open it: Muxy sidebar -> work -> $name"
'''

BOARD = '''settings:
  push_to_default_branch: {push}
features:
  widgets:
    status: building
    mandate: 2026-12-08
    in_progress: "Steps 2-3 per handoffs/widgets.md"
    next_steps:
      - {{ step: "Scaffold importer", done: true }}
      - {{ step: "Write scripts/migrate.sh", done: false }}
      - {{ step: "Write scripts/verify.sh", done: false }}
  reports:
    status: planned
    owner: someone-else
    mandate: 2026-12-08
last_session:
  date: 2026-12-08
  summary: base
'''
HANDOFF = '<handoff>\n<first-action>\n1. `git fetch -q origin && git switch -c widgets-step-2 origin/master`\n</first-action>\n</handoff>\n'


def run(cwd, *args, env=None, check=True):
    r = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f'{args} in {cwd}: {r.stdout}{r.stderr}')
    return r


def expect(name, cond, detail=''):
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'\n     {detail}'))
    if not cond:
        fails.append(name)


def setup(push=False, spawner=True):
    root = tempfile.mkdtemp(prefix='cr-')
    env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@t')
    bindir = os.path.join(root, 'bin'); os.makedirs(bindir)
    if spawner:
        p = os.path.join(bindir, 'agent-spawn'); open(p, 'w').write(FAKE_SPAWN); os.chmod(p, 0o755)
    # PATH without any real agent-spawn: only system dirs plus the fake.
    env['PATH'] = bindir + ':/usr/bin:/bin:/usr/sbin:/sbin:' + os.path.dirname(GIT)
    g = lambda cwd, *a: run(cwd, GIT, *a, env=env).stdout.strip()
    remote = os.path.join(root, 'remote.git'); g(root, 'init', '-q', '--bare', '-b', 'master', remote)
    clone = os.path.join(root, 'clone'); g(root, 'clone', '-q', remote, clone)
    os.makedirs(f'{clone}/.continuity/handoffs')
    open(f'{clone}/.continuity/feature-status.yml', 'w').write(BOARD.format(push='true' if push else 'false'))
    open(f'{clone}/.gitignore', 'w').write('.continuity/last-activity.txt\n.claude/\n')
    open(f'{clone}/app.js', 'w').write('v1\n')
    g(clone, 'add', '-A'); g(clone, 'commit', '-qm', 'init'); g(clone, 'push', '-q', 'origin', 'master')
    g(clone, 'remote', 'set-head', 'origin', '-a')
    wt = os.path.join(clone, '.claude', 'worktrees', 'me')
    g(clone, 'worktree', 'add', '-q', '-b', 'feature', wt)
    # this session: code on the branch, then the mandate's handoff written but not saved
    open(f'{wt}/app.js', 'w').write('v2-WIP\n'); g(wt, 'commit', '-qam', 'code wip')
    os.makedirs(f'{wt}/.continuity/handoffs', exist_ok=True)
    open(f'{wt}/.continuity/handoffs/widgets.md', 'w').write(HANDOFF)
    return root, env, g, remote, clone, wt


def relay(wt, env, *args):
    r = run(wt, RELAY, *args, env=env, check=False)
    return r.returncode, (r.stdout + r.stderr).strip()


def spawn_log(root):
    p = os.path.join(root, 'spawn.log')
    return open(p).read() if os.path.exists(p) else ''


def origin_file(g, clone, path):
    g(clone, 'fetch', '-q', 'origin')
    r = subprocess.run([GIT, 'show', f'origin/master:{path}'], cwd=clone, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


# 1. No opt-in: the board (owner + handoff) is on origin/master before the spawn; code is not.
root, env, g, remote, clone, wt = setup()
rc, out = relay(wt, env, 'widgets')
log = spawn_log(root)
expect('1 exit 0', rc == 0, out)
expect('1 spawned with /startup', 'agent-spawn widgets-1 --prompt /startup' in log, log)
expect('1 owner on origin at spawn time', 'board-ok' in log, log)
expect('1 handoff branch renamed on origin at spawn time', 'handoff-ok' in log, log)
expect('1 RELAY line', 'RELAY: widgets-1 spawned — owns widgets' in out, out)
expect('1 Open it copied', '  Open it: Muxy sidebar -> work -> widgets-1' in out, out)
expect('1 check-on-them line', 'Check on them: agent-spawn status' in out, out)
expect('1 code not shipped', origin_file(g, clone, 'app.js') == 'v1\n', out)
shutil.rmtree(root)

# 2. A failed spawn takes the owner back and restores the handoff branch, on origin too.
root, env, g, remote, clone, wt = setup()
open(os.path.join(root, 'spawn-fail'), 'w').write('widgets-1\n')
rc, out = relay(wt, env, 'widgets')
board = origin_file(g, clone, '.continuity/feature-status.yml')
expect('2 exit 1', rc == 1, out)
expect('2 MANDATE kept line', "MANDATE: widgets kept — widgets-1 didn't start" in out, out)
expect('2 Open it copied', '  Open it: in a new terminal tab, run: wt widgets-1 -- /startup' in out, out)
expect('2 owner removed on origin', 'owner: widgets-1' not in board, board)
expect('2 mandate kept on origin', 'mandate: 2026-12-08' in board.split('reports:')[0], board)
expect('2 handoff branch restored', 'switch -c widgets-step-2' in (origin_file(g, clone, '.continuity/handoffs/widgets.md') or ''), out)
expect('2 no check-on-them', 'Check on them' not in out, out)
shutil.rmtree(root)

# 3. The board can't land (conflict): nothing spawns, the owner isn't left set.
root, env, g, remote, clone, wt = setup()
open(f'{clone}/.continuity/feature-status.yml', 'w').write(BOARD.format(push='false').replace('summary: base', 'summary: PEER'))
g(clone, 'commit', '-qam', 'peer'); g(clone, 'push', '-q', 'origin', 'master')
open(f'{wt}/.continuity/feature-status.yml', 'w').write(BOARD.format(push='false').replace('summary: base', 'summary: OURS'))
rc, out = relay(wt, env, 'widgets')
expect('3 exit 2', rc == 2, out)
expect('3 NOT RELAYED', out.startswith('NOT RELAYED'), out)
expect('3 CONFLICT line passed on', 'CONFLICT' in out, out)
expect('3 nothing spawned', spawn_log(root) == '', spawn_log(root))
expect('3 owner not left in the checkout', 'owner: widgets-1' not in open(f'{wt}/.continuity/feature-status.yml').read(), out)
shutil.rmtree(root)

# 4. A taken name moves to the next number.
root, env, g, remote, clone, wt = setup()
os.makedirs(f'{clone}/.claude/worktrees/widgets-1')
rc, out = relay(wt, env, 'widgets')
expect('4 picks widgets-2', 'agent-spawn widgets-2 --prompt /startup' in spawn_log(root), out + spawn_log(root))
shutil.rmtree(root)

# 5. No agent-spawn: exit 3, the board is untouched.
root, env, g, remote, clone, wt = setup(spawner=False)
before = open(f'{wt}/.continuity/feature-status.yml').read()
rc, out = relay(wt, env, 'widgets')
expect('5 exit 3 NO SPAWNER', rc == 3 and out.startswith('NO SPAWNER'), out)
expect('5 board untouched', open(f'{wt}/.continuity/feature-status.yml').read() == before, out)
shutil.rmtree(root)

# 6. Refusals: a row owned by another checkout, a row with no mandate, more than four.
root, env, g, remote, clone, wt = setup()
before = open(f'{wt}/.continuity/feature-status.yml').read()
rc, out = relay(wt, env, 'reports')
expect('6 owned elsewhere refused', rc == 3 and 'someone-else' in out, out)
rc, out = relay(wt, env, 'nosuch')
expect('6 unknown row refused', rc == 3 and 'nosuch' in out, out)
rc, out = relay(wt, env, 'a', 'b', 'c', 'd', 'e')
expect('6 more than four refused', rc == 3, out)
expect('6 nothing spawned or changed', spawn_log(root) == '' and open(f'{wt}/.continuity/feature-status.yml').read() == before, out)
shutil.rmtree(root)

# 7. --detach lets go of the branch before the spawn, so the new worktree can take it.
root, env, g, remote, clone, wt = setup()
rc, out = relay(wt, env, '--detach', 'widgets')
expect('7 detached at spawn time', 'head=detached' in spawn_log(root), spawn_log(root))
expect('7 branch still exists', g(clone, 'rev-parse', '--verify', '-q', 'feature') != '', out)
shutil.rmtree(root)

# 8. Opted-in project: same result.
root, env, g, remote, clone, wt = setup(push=True)
rc, out = relay(wt, env, 'widgets')
expect('8 opted in: board on origin at spawn', rc == 0 and 'board-ok handoff-ok' in spawn_log(root), out + spawn_log(root))
shutil.rmtree(root)

# 9. A branch commit that mixes code with .continuity/ makes continuity-save print a NOTE
#    first; the board still lands, so the relay must still spawn.
root, env, g, remote, clone, wt = setup()
open(f'{wt}/app.js', 'w').write('v3\n'); os.makedirs(f'{wt}/.continuity/decisions', exist_ok=True)
open(f'{wt}/.continuity/decisions/m.md', 'w').write('# m\n'); g(wt, 'add', '-A', 'app.js', '.continuity/decisions/m.md'); g(wt, 'commit', '-qm', 'mixed')
rc, out = relay(wt, env, 'widgets')
expect('9 mixed commit: still relayed', rc == 0 and 'board-ok' in spawn_log(root), out + spawn_log(root))
shutil.rmtree(root)

# 10. --detach and a failed spawn: back on the branch, and the branch's board has no ghost owner.
root, env, g, remote, clone, wt = setup()
open(os.path.join(root, 'spawn-fail'), 'w').write('widgets-1\n')
rc, out = relay(wt, env, '--detach', 'widgets')
expect('10 back on the branch', g(wt, 'symbolic-ref', '-q', '--short', 'HEAD') == 'feature', out)
expect('10 branch board has no owner', 'owner: widgets-1' not in g(wt, 'show', 'feature:.continuity/feature-status.yml'), out)
expect('10 origin board has no owner', 'owner: widgets-1' not in origin_file(g, clone, '.continuity/feature-status.yml'), out)
shutil.rmtree(root)

# 11. The same feature twice, or a name sed can't take literally: refused, nothing touched.
root, env, g, remote, clone, wt = setup()
before = open(f'{wt}/.continuity/feature-status.yml').read()
rc, out = relay(wt, env, 'widgets', 'widgets')
expect('11 duplicate refused', rc == 3 and spawn_log(root) == '', out)
rc, out = relay(wt, env, 'wid.gets')
expect('11 odd name refused', rc == 3, out)
expect('11 board untouched', open(f'{wt}/.continuity/feature-status.yml').read() == before, out)
shutil.rmtree(root)

print('\nFAILED:', fails if fails else 'none')
sys.exit(1 if fails else 0)
