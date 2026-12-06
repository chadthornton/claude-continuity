"""Scenario tests for lib/continuity-map. Run: python3 tests/test_continuity_map.py"""
import json, os, re, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAP = os.path.join(ROOT, 'lib', 'continuity-map')
_save_py = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_continuity_save.py')
ns = {'__file__': _save_py}
exec(open(_save_py).read().split('# 1. Feature branch')[0], ns)
git, write, expect, ENV, fails = ns['git'], ns['write'], ns['expect'], ns['ENV'], ns['fails']

NOW = 1_800_000_000            # a fixed clock
DAY, WEEK = 86400, 604800


def enc(path):
    return re.sub(r'[^A-Za-z0-9-]', '-', path)


def commit_at(d, msg, when):
    e = dict(ENV); e['GIT_AUTHOR_DATE'] = e['GIT_COMMITTER_DATE'] = f'{int(when)} +0000'
    subprocess.run(['git', 'add', '-A'], cwd=d, env=e, check=True)
    subprocess.run(['git', 'commit', '-qm', msg], cwd=d, env=e, check=True)


def session(sess, dirname, rel, when):
    p = os.path.join(sess, dirname, rel)
    write(p, '{}\n')
    os.utime(p, (when, when))


BOARD = '''features:
  alpha:
    status: building
    kind: Maintenance
    next_steps:
      - { step: "One", done: false }
  beta:
    status: backlog
  gamma:
    status: shipped
    kind: scaling
  delta:
    status: weird
    owner: d-fix
workflows:
  weekly:
    trigger: "Weekly"
'''

base = os.path.realpath(tempfile.mkdtemp())
root = os.path.join(base, 'Projects'); sess = os.path.join(base, 'sessions')
os.makedirs(root); os.makedirs(sess)

# app: a board, two board commits (this week, 3 weeks ago) and one outside the window.
app = os.path.join(root, 'app')
git(app if os.makedirs(app) is None else app, 'init', '-q', '-b', 'main')
write(f'{app}/.continuity/feature-status.yml', BOARD)
commit_at(app, 'old', NOW - 20 * WEEK)
write(f'{app}/.continuity/decisions/alpha.md', 'x\n'); commit_at(app, 'w3', NOW - 3 * WEEK - DAY)
write(f'{app}/.continuity/decisions/alpha.md', 'y\n'); commit_at(app, 'w0', NOW - DAY)
write(f'{app}/code.txt', 'c\n'); commit_at(app, 'code only', NOW - DAY)

# loner: no board, sessions in the window. idle: no board, nothing in the window.
loner = os.path.join(root, 'loner.v2'); os.makedirs(loner)
os.makedirs(os.path.join(root, 'idle'))
# a project whose name starts with another's: its sessions are its own
os.makedirs(os.path.join(root, 'app-old'))

E = enc(app)
session(sess, E, 's1.jsonl', NOW - 2 * DAY)                                   # main checkout, week 0
session(sess, E + '--claude-worktrees-alpha-2', 's2.jsonl', NOW - 8 * DAY)     # alpha, week 1
session(sess, E + '--claude-worktrees-alpha-2', 's3/subagents/a.jsonl', NOW - 300)  # alpha, live subagent
session(sess, E + '--claude-worktrees-alphabet', 's4.jsonl', NOW - 9 * DAY)    # not alpha: loose
session(sess, E + '--claude-worktrees-beta', 's5.jsonl', NOW - 30 * WEEK)      # outside the window
session(sess, enc(loner), 's6.jsonl', NOW - 15 * DAY)                          # loner, week 2
session(sess, enc(os.path.join(root, 'app-old')), 's7.jsonl', NOW - DAY)       # app-old, not app
session(sess, E + '--claude-worktrees-d-fix', 's9.jsonl', NOW - 2 * DAY)        # delta, by owner
session(sess, E + '-tools-probe', 's10.jsonl', NOW - 2 * DAY)                  # a subfolder of app
session(sess, enc('/elsewhere/proj'), 's8.jsonl', NOW - DAY)                   # outside the root: ignored

# wt:status --all: gamma has a running worktree; loner a running one too.
wt = os.path.join(base, 'wt')
write(wt, '#!/bin/bash\nprintf "repo\\tpath\\tname\\tverdict\\tstate\\tuncommitted\\tunpushed\\tbranch\\tlock_pid\\tactivity\\n"\n'
          f'printf "{app}\\t{app}/.claude/worktrees/gamma-1\\tgamma-1\\trunning\\trunning\\t0\\t0\\tb\\t\\tworking\\n"\n'
          f'printf "{app}\\t{app}/.claude/worktrees/stray\\tstray\\thas-work\\tended\\t1\\t0\\tb\\t\\tidle\\n"\n'
          f'printf "{app}\\t{app}/.claude/worktrees/d-fix\\td-fix\\trunning\\trunning\\t0\\t0\\tb\\t\\tworking\\n"\n'
          f'printf "{os.path.join(root, "app-old")}\\t{root}/app-old/.claude/worktrees/gone\\tgone\\torphan\\trunning\\t0\\t0\\tb\\t\\tworking\\n"\n'
          f'printf "{loner}\\t{loner}/.claude/worktrees/x\\tx\\trunning\\trunning\\t0\\t0\\tb\\t\\tworking\\n"\n')
os.chmod(wt, 0o755)

env = dict(ENV, CONTINUITY_MAP_WT=wt, CONTINUITY_MAP_SESSIONS=sess, CONTINUITY_MAP_NOW=str(NOW))
r = subprocess.run([MAP, '--root', root, '--weeks', '4'], env=env, capture_output=True, text=True)
try:
    doc = json.loads(r.stdout)
except ValueError:
    doc = None
expect('M0 exit 0, JSON out', r.returncode == 0 and doc is not None, r.stdout[:300] + r.stderr[:300])
doc = doc or {'projects': [], 'weeks': []}
P = {p['name']: p for p in doc['projects']}

expect('M1 four weekly bins, newest first, dated by their first day',
       doc['weeks'] == ['2027-01-08', '2027-01-01', '2026-12-25', '2026-12-18'], doc['weeks'])
expect('M2 projects: boards, and board-less ones only with activity', sorted(P) == ['app', 'app-old', 'loner.v2'], sorted(P))
a = P.get('app', {'rows': [], 'weekly': {}, 'loose': {}})
expect('M3 board commits binned; code-only commits and old ones left out', a['weekly'].get('board') == [1, 0, 0, 1], a['weekly'])
expect('M4 every session file in the project counts by week', a['weekly'].get('sessions') == [4, 2, 0, 0], a['weekly'])
R = {x['name']: x for x in a['rows']}
expect('M5 feature rows only', sorted(R) == ['alpha', 'beta', 'delta', 'gamma'], sorted(R))
expect('M6 status folded to a state', [R.get(n, {}).get('state') for n in ['alpha', 'beta', 'gamma', 'delta']] == ['active', 'planned', 'done', 'other'], R)
expect('M7 kind lower-cased; absent is null', (R['alpha']['kind'], R['gamma']['kind'], R['beta']['kind']) == ('maintenance', 'scaling', None), R)
expect('M16 a worktree the row owns counts for it, not as loose', R['delta']['weekly'] == [1, 0, 0, 0] and 'd-fix' not in a['loose'].get('worktrees', []), (R['delta'], a['loose']))
expect('M17 an orphaned worktree does not make a project live', P.get('app-old', {}).get('live') is False, P.get('app-old'))
expect('M8 a <row>-N worktree session counts for the row', R['alpha']['weekly'] == [1, 1, 0, 0], R['alpha'])
expect('M9 a subagent written in the last 15 min makes the row live', R['alpha']['live'] is True and R['beta']['live'] is False, R)
expect('M10 a running worktree named for the row makes it live, and is listed',
       R['gamma']['live'] is True and [s['name'] for s in R['gamma']['sessions']] == ['gamma-1'], R['gamma'])
expect('M11 unmatched worktrees are loose: alphabet is not alpha-N',
       a['loose'].get('worktrees') == ['alphabet', 'stray'] and a['loose'].get('weekly') == [0, 1, 0, 0], a['loose'])
expect('M12 the project is live', a.get('live') is True, a.get('live'))
l = P.get('loner.v2', {})
expect('M13 board-less project: no rows, its sessions by week, live from its worktree',
       l.get('board') is False and l.get('rows') == [] and l.get('weekly', {}).get('sessions') == [0, 0, 1, 0] and l.get('live') is True, l)
expect('M14 a project named like another keeps its own sessions', P.get('app-old', {}).get('weekly', {}).get('sessions') == [1, 0, 0, 0], P.get('app-old'))

# M15. --publish-dir stages the page and the data, without local paths.
pub = os.path.join(base, 'pub')
r = subprocess.run([MAP, '--root', root, '--weeks', '4', '--publish-dir', pub], env=env, capture_output=True, text=True)
pj = json.load(open(os.path.join(pub, 'map.json'))) if os.path.exists(os.path.join(pub, 'map.json')) else {'projects': [{'path': 1}]}
expect('M15 publish dir holds index.html and map.json without paths, nothing on stdout',
       r.returncode == 0 and r.stdout == '' and os.path.exists(os.path.join(pub, 'index.html')) and all('path' not in p for p in pj['projects']) and len(pj['projects']) == 3, r.stderr)

print(f'\n{len(fails)} failed' if fails else '\nall passed')
sys.exit(1 if fails else 0)
