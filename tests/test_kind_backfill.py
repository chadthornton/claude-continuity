"""Scenario tests for lib/continuity-kind-backfill. Run: python3 tests/test_kind_backfill.py"""
import os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BF = os.path.join(ROOT, 'lib', 'continuity-kind-backfill')
_save_py = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_continuity_save.py')
ns = {'__file__': _save_py}
exec(open(_save_py).read().split('# 1. Feature branch')[0], ns)
git, write, expect, ENV, fails = ns['git'], ns['write'], ns['expect'], ns['ENV'], ns['fails']

BOARD = '''features:
  checkout:
    status: building
    next: "Card form"
    next_steps:
      - { step: "Fix the flaky payment test", done: false }
  bugfixes:
    status: building
    summary: >
      Small fixes the review found,
      kept together.
  speed:
    status: planned
    next: "Cut page latency"
    size: M
    inferred: [size]

  # the launch is a milestone
  launch:
    kind: milestone
    status: building
workflows:
  weekly:
    trigger: "Weekly"
gotchas:
  - "Rows above me grow; my line number moves"
'''


def project(root, name, board=BOARD, dirty=False):
    d = os.path.join(root, name)
    os.makedirs(d)
    git(d, 'init', '-q', '-b', 'main')
    write(f'{d}/.continuity/feature-status.yml', board)
    git(d, 'add', '-A'); git(d, 'commit', '-qm', 'init')
    if dirty:
        write(f'{d}/.continuity/decisions/x.md', 'wip\n')
    return d


base = os.path.realpath(tempfile.mkdtemp())
root = os.path.join(base, 'Projects')
os.makedirs(root)
clean = project(root, 'clean')
project(root, 'dirty', dirty=True)
live = project(root, 'live')
wt = os.path.join(base, 'wt')
write(wt, '#!/bin/bash\nprintf "repo\\tpath\\tname\\tverdict\\tstate\\n"\n'
          f'printf "{live}\\t{live}/.claude/worktrees/a\\ta\\trunning\\trunning\\n"\n')
os.chmod(wt, 0o755)
log = os.path.join(base, 'saves')
save = os.path.join(base, 'save')
write(save, f'#!/bin/bash\necho "$(pwd -P) $*" >> {log}\n')
os.chmod(save, 0o755)
sess = os.path.join(base, 'sessions'); os.makedirs(sess)
env = dict(ENV, CONTINUITY_BACKFILL_WT=wt, CONTINUITY_BACKFILL_SAVE=save, CONTINUITY_BACKFILL_SESSIONS=sess)
import re, time
busy = project(root, 'busy')                         # a session open in the main checkout, no worktree
write(os.path.join(sess, re.sub(r'[^A-Za-z0-9-]', '-', busy), 's.jsonl'), '{}\n')
stale = project(root, 'stale')                       # its last session ended long ago
sp = os.path.join(sess, re.sub(r'[^A-Za-z0-9-]', '-', stale), 's.jsonl'); write(sp, '{}\n'); os.utime(sp, (time.time() - 7200,) * 2)


def run(*args):
    out = os.path.join(base, 'out')
    r = subprocess.run([BF, '--root', root, '--out', out] + list(args), env=env, capture_output=True, text=True)
    return r, out


def read(p):
    return open(p).read() if os.path.exists(p) else ''


# K1. Dry run: proposals per row, nothing written, dirty and live boards skipped.
r, out = run()
expect('K1 exit 0', r.returncode == 0, r.stderr)
props = [l.split('\t') for l in read(f'{out}/proposals.tsv').splitlines()[1:]]
expect('K1 a kind per row without one; milestone and workflow rows left alone',
       [(p[1], p[2]) for p in props if p[0] == 'clean'] == [('checkout', 'feature'), ('bugfixes', 'maintenance'), ('speed', 'scaling')], props)
expect('K1 steps do not decide the kind ("Fix" in a step)', props and props[0][3] == '', props)
skipped = dict(l.split('\t') for l in read(f'{out}/skipped.tsv').splitlines())
expect('K1 dirty and live boards skipped with reasons',
       skipped.get('dirty') == 'uncommitted .continuity edits' and skipped.get('live') == 'a session is running on it', skipped)
expect('K1 a session in the main checkout counts as running; an old one does not',
       skipped.get('busy') == 'a session is running on it' and 'stale' not in skipped, skipped)
expect('K1 nothing written, nothing saved', read(f'{clean}/.continuity/feature-status.yml') == BOARD and not os.path.exists(log))
e = read(f'{out}/boards/clean.yml')
expect('K1 kind and inferred inside each row; an existing inferred list kept',
       '      - { step: "Fix the flaky payment test", done: false }\n    kind: feature\n    inferred: [kind]\n  bugfixes:' in e
       and '    inferred: [size, kind]\n    kind: scaling\n\n  # the launch is a milestone' in e
       and '      kept together.\n    kind: maintenance\n    inferred: [kind]\n' in e, e)
expect('K1 the diff names the project', '--- clean/.continuity/feature-status.yml' in read(f'{out}/all.diff'))

# K2. --apply writes the clean board and saves it in its project; a rerun proposes nothing there.
r, out = run('--apply')
expect('K2 applied: board written, save run in the project',
       r.returncode == 0 and read(f'{clean}/.continuity/feature-status.yml') == e and clean + ' -m continuity: kind on every row (inferred, backfill)' in read(log).splitlines(), (r.stderr, read(log)))
git(clean, 'commit', '-qam', 'saved')
r, out = run()
expect('K2 rerun: every row has a kind now', 'clean\tevery row has a kind' in read(f'{out}/skipped.tsv'), read(f'{out}/skipped.tsv'))

# K4. --out keeps files it did not write.
keep = os.path.join(base, 'out', 'keep.yml'); write(keep, 'mine\n')
r, out = run()
expect('K4 --out leaves other files alone', read(keep) == 'mine\n', os.listdir(out))

# K5. --apply with no working wt:status writes nothing: it can't tell which boards are busy.
before = read(f'{stale}/.continuity/feature-status.yml')
r = subprocess.run([BF, '--root', root, '--out', os.path.join(base, 'o5'), '--apply'], env=dict(env, CONTINUITY_BACKFILL_WT='/nonexistent'), capture_output=True, text=True)
expect('K5 apply refused without wt:status', r.returncode != 0 and read(f'{stale}/.continuity/feature-status.yml') == before, r.stdout + r.stderr)

# K6. A checkout whose board is behind origin's (another checkout landed a board save) is
#     skipped: writing its stale copy would fight the newer board when it next pulls.
bare = os.path.join(base, 'behind.git')
subprocess.run(['git', 'init', '-q', '--bare', '-b', 'main', bare], check=True)
behind = project(root, 'behind')
git(behind, 'remote', 'add', 'origin', bare); git(behind, 'push', '-q', '-u', 'origin', 'main')
other = os.path.join(base, 'other-clone')
subprocess.run(['git', 'clone', '-q', bare, other], check=True, env=ENV)
write(f'{other}/.continuity/feature-status.yml', BOARD.replace('next: "Card form"', 'next: "Card form, newer"'))
git(other, 'add', '-A'); git(other, 'commit', '-qm', 'continuity: newer board'); git(other, 'push', '-q', 'origin', 'main')
before = read(f'{behind}/.continuity/feature-status.yml')
r, out = run('--apply')
skipped = dict(l.split('\t') for l in read(f'{out}/skipped.tsv').splitlines())
expect('K6 a board behind origin is skipped and left alone',
       skipped.get('behind', '').startswith('board is behind origin') and read(f'{behind}/.continuity/feature-status.yml') == before, skipped)

# K7. A row written with an inline value (`name: 1`) gets no field under it: that would not be YAML.
r7 = subprocess.run([BF, '--file', os.path.join(base, 'k7', '.continuity', 'feature-status.yml'), '--out', os.path.join(base, 'o7'), '--apply'], env=env, capture_output=True, text=True) if write(os.path.join(base, 'k7', '.continuity', 'feature-status.yml'), 'features:\n  a: 1\n  b:\n    status: x\n') is None else None
k7 = read(os.path.join(base, 'k7', '.continuity', 'feature-status.yml'))
expect('K7 inline-value row left alone; a normal row still gets its kind', k7.startswith('features:\n  a: 1\n  b:\n') and k7.count('kind:') == 1, k7)
write(os.path.join(base, 'k8', '.continuity', 'feature-status.yml'), 'features:\n  a: 1\n')
subprocess.run([BF, '--file', os.path.join(base, 'k8', '.continuity', 'feature-status.yml'), '--out', os.path.join(base, 'o8')], env=env, capture_output=True, text=True)
expect('K8 a board whose only kindless rows are inline is not called done', 'every row has a kind' not in read(os.path.join(base, 'o8', 'skipped.tsv')) and 'name: value' in read(os.path.join(base, 'o8', 'skipped.tsv')), read(os.path.join(base, 'o8', 'skipped.tsv')))

# K3. --file edits one board without the dirty/live checks.
r2 = subprocess.run([BF, '--file', os.path.join(live, '.continuity/feature-status.yml'), '--out', os.path.join(base, 'o3')], env=env, capture_output=True, text=True)
expect('K3 --file proposes for a live board', r2.returncode == 0 and len(read(os.path.join(base, 'o3', 'proposals.tsv')).splitlines()) == 4, r2.stdout + r2.stderr)

print(f'\n{len(fails)} failed' if fails else '\nall passed')
sys.exit(1 if fails else 0)
