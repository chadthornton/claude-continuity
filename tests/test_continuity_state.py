"""Scenario tests for skills/startup/continuity-state. Run: python3 tests/test_continuity_state.py"""
import os, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(__file__))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, 'skills', 'startup', 'continuity-state')
# reuse helpers without running the save scenarios
_save_py = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_continuity_save.py')
ns = {'__file__': _save_py}
exec(open(_save_py).read().split('# 1. Feature branch')[0], ns)
git, write, save, setup, expect, ENV, fails = ns['git'], ns['write'], ns['save'], ns['setup'], ns['expect'], ns['ENV'], ns['fails']


def state(cwd, *args):
    r = subprocess.run([STATE] + list(args), cwd=cwd, env=ENV, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def section(out, name):
    """Lines under '--- name' up to the next '--- ' header."""
    lines, on = [], False
    for ln in out.splitlines():
        if ln.startswith('--- '):
            on = ln == f'--- {name}'
            continue
        if on:
            lines.append(ln)
    return '\n'.join(lines).strip()


# S1. Fresh checkout: board read locally; identity, log and uncommitted files reported.
root, remote, clone, wt = setup()
write(f'{wt}/app.js', 'edited\n')
write(f'{wt}/.continuity/last-activity.txt', 'line1\nsession ended 10:00\n')
rc, out = state(wt)
expect('S1 exit 0', rc == 0, out)
expect('S1 identity line', out.splitlines()[0] == 'checkout: wt  branch: feature', out.splitlines()[:1])
expect('S1 board is local', 'board: local' in out, out)
expect('S1 feature-status content', 'summary: base' in section(out, 'feature-status.yml'), out)
expect('S1 uncommitted lists app.js', section(out, 'uncommitted') == 'app.js', section(out, 'uncommitted'))
expect('S1 log shows init', 'init' in section(out, 'git log'), section(out, 'git log'))
expect('S1 last-activity tail', 'session ended 10:00' in section(out, 'last-activity.txt'), out)
expect('S1 no handoffs', section(out, 'handoffs') == '(none)', section(out, 'handoffs'))
shutil.rmtree(root)

# S2. Stale checkout: another session landed continuity → board read from origin.
root, remote, clone, wt = setup()
write(f'{clone}/.continuity/feature-status.yml', ns['STATUS'].format(push='true').replace('summary: base', 'summary: PEER'))
write(f'{clone}/.continuity/handoffs/a.md', '<handoff>peer</handoff>\n')
git(clone, 'add', '-A'); git(clone, 'commit', '-qm', 'peer board'); git(clone, 'push', '-q', 'origin', 'master')
rc, out = state(wt)
expect('S2 exit 0', rc == 0, out)
expect('S2 board from origin, count', 'board: origin/master (1 continuity commit(s) behind)' in out, out)
expect('S2 origin content shown', 'summary: PEER' in section(out, 'feature-status.yml'), out)
expect('S2 handoffs from origin', section(out, 'handoffs') == '.continuity/handoffs/a.md', section(out, 'handoffs'))
expect('S2 checkout untouched', 'summary: base' in open(f'{wt}/.continuity/feature-status.yml').read(), '')
# show <path> reads from the same source as the board
rc, out = state(wt, 'show', 'handoffs/a.md')
expect('S2 show reads origin', rc == 0 and out.strip() == '<handoff>peer</handoff>', out)
shutil.rmtree(root)

# S3. Local handoffs, legacy and per-feature, listed; show reads the working copy when fresh.
root, remote, clone, wt = setup()
write(f'{wt}/.continuity/handoff.md', 'legacy\n')
write(f'{wt}/.continuity/handoffs/b.md', 'feature b\n')
rc, out = state(wt)
expect('S3 both handoffs listed', section(out, 'handoffs') == '.continuity/handoff.md\n.continuity/handoffs/b.md', section(out, 'handoffs'))
rc, out = state(wt, 'show', 'handoffs/b.md')
expect('S3 show reads working copy', rc == 0 and out.strip() == 'feature b', out)
rc, out = state(wt, 'show', 'decisions/missing.md')
expect('S3 show missing → exit 1', rc == 1, out)
shutil.rmtree(root)

# S4. No .continuity/ → exit 3 pointing at continuity-init.
import tempfile
bare = tempfile.mkdtemp()
git(bare, 'init', '-q')
rc, out = state(bare)
expect('S4 exit 3 + init hint', rc == 3 and 'continuity-init' in out, out)
shutil.rmtree(bare)

# S5. No origin remote → board local, no fetch error noise.
root = tempfile.mkdtemp()
git(root, 'init', '-q', '-b', 'master')
write(f'{root}/.continuity/feature-status.yml', 'features: {}\n')
git(root, 'add', '-A'); git(root, 'commit', '-qm', 'init')
rc, out = state(root)
expect('S5 exit 0, local, quiet', rc == 0 and 'board: local' in out and 'fatal' not in out, out)
shutil.rmtree(root)

# S6. No git at all: board, handoffs and last activity still print; git sections say so.
plain = tempfile.mkdtemp()
write(f'{plain}/.continuity/feature-status.yml', 'features:\n  a: {}\n')
write(f'{plain}/.continuity/handoffs/a.md', 'h\n')
rc, out = state(plain)
expect('S6 exit 0 without git', rc == 0, out)
expect('S6 board printed', 'features:' in section(out, 'feature-status.yml'), out)
expect('S6 handoff listed', section(out, 'handoffs') == '.continuity/handoffs/a.md', out)
expect('S6 git sections marked', section(out, 'git log') == '(not a git repository)', out)
rc, out = state(plain, 'show', 'handoffs/a.md')
expect('S6 show works without git', rc == 0 and out.strip() == 'h', out)
shutil.rmtree(plain)

# S7. This checkout's own landed saves don't make it look stale.
root, remote, clone, wt = setup()
write(f'{wt}/.continuity/decisions/a.md', '# a\n')
rc, o = save(wt)
rc, out = state(wt)
expect('S7 own landed save → board local', 'board: local' in out, (o, out))
write(f'{clone}/.continuity/decisions/p.md', '# peer\n')
git(clone, 'pull', '-q', 'origin', 'master'); git(clone, 'add', '-A'); git(clone, 'commit', '-qm', 'peer'); git(clone, 'push', '-q', 'origin', 'master')
rc, out = state(wt)
expect('S7 a peer commit → stale, counted once', 'board: origin/master (1 continuity commit(s) behind)' in out, out)
shutil.rmtree(root)

# S8. show refuses paths that leave .continuity/.
root, remote, clone, wt = setup()
write(f'{wt}/.env', 'TOKEN=secret\n')
for bad in ['../.env', '/etc/hosts', 'decisions/../../.env']:
    rc, out = state(wt, 'show', bad)
    expect(f'S8 refuses {bad}', rc == 3 and 'secret' not in out and 'localhost' not in out, out)
shutil.rmtree(root)

# S9. Peer commits the branch already absorbed through a sync don't count as behind.
root, remote, clone, wt = setup()
write(f'{wt}/.continuity/decisions/a.md', '# a\n'); save(wt)
git(clone, 'pull', '-q', 'origin', 'master')
write(f'{clone}/.continuity/decisions/p.md', '# P\n'); git(clone, 'add', '-A'); git(clone, 'commit', '-qm', 'P'); git(clone, 'push', '-q', 'origin', 'master')
write(f'{wt}/.continuity/decisions/b.md', '# b\n'); rc, o = save(wt)            # lands b, syncs (absorbs P)
rc, out = state(wt)
expect('S9 synced branch reads local', 'board: local' in out, (o, out))
write(f'{clone}/.continuity/decisions/q.md', '# Q\n'); git(clone, 'pull', '-q', 'origin', 'master')
git(clone, 'add', '-A'); git(clone, 'commit', '-qm', 'Q'); git(clone, 'push', '-q', 'origin', 'master')
rc, out = state(wt)
expect('S9 only Q counts', 'board: origin/master (1 continuity commit(s) behind)' in out, out)
shutil.rmtree(root)

# --- Large boards: above the size limit the board is summarised, one row at a time on request.
def big_board(pad=60):
    filler = ''.join(
        '      - { step: "filler step %d %s", done: %s }\n' % (i, 'x' * 300, 'true' if i % 2 else 'false')
        for i in range(pad))
    return (
        'settings:\n  push_to_default_branch: true\n\n'
        'features:\n'
        '  alpha:\n    status: building\n    phase: 1\n    owner: wt-a\n    next: "Ship alpha"\n'
        '    summary: >\n      Alpha summary text that the dashboard never shows.\n'
        '    next_steps:\n'
        '      - { step: "said \\"done: true }\\" in a note", done: false }\n'
        '      - { step: "second", gate: approval, done: false }\n'
        '      - { step: "third", done: true }\n'
        + filler +
        '    in_progress: "alpha step 2"\n'
        '  beta:\n    status: planned\n    next: "' + 'n' * 400 + '"\n'
        '    next_steps:\n      - step: "block one"\n        done: true\n      - step: "block two"\n        done: false\n'
        '    in_progress: null\n'
        '  gamma:\n    status: parked\n    next_steps: [one, two]\n'
        '  delta:\n    status: polishing\n    next_steps: []\n'
        'workflows:\n  audit:\n    last_run: null\n    summary: "Weekly audit"\n'
        '    steps:\n      - "pull counts"\n      - "write report"\n'
        'last_session:\n  date: 2026-10-11\n  feature: alpha\n  summary: "did things"\n'
        '  blind_spots:\n    - "' + 'b' * 300 + '"\n'
        'gotchas:\n  - "Short gotcha one"\n  - >\n    Folded gotcha whose first line is here\n'
        '    and continues ' + 'g' * 300 + '\n')


# S10. A board over the limit prints a per-row summary: fields kept, steps counted, bulk left out.
plain = tempfile.mkdtemp()
BIG = big_board()
write(f'{plain}/.continuity/feature-status.yml', BIG)
rc, out = state(plain)
sec = section(out, 'feature-status.yml')
expect('S10 exit 0', rc == 0, out[:400])
expect('S10 says it is summarised and how to read a row', 'SUMMARISED' in sec and 'continuity-state row <name>' in sec, sec[:400])
expect('S10 summary under the limit and far smaller than the board',
       len(sec.encode()) < 16384 and len(sec) < len(BIG) / 4, (len(sec), len(BIG)))
expect('S10 one-line steps counted, quoted "done: true" ignored', 'next_steps: 32 open, 31 done' in sec, sec[:900])
expect('S10 multi-line steps counted', 'next_steps: 1 open, 1 done' in sec, sec)
expect('S10 unparseable steps say so, no number', 'next_steps: unreadable' in sec, sec)
expect('S10 empty steps', 'next_steps: 0 open, 0 done' in sec, sec)
expect('S10 row fields kept', all(k in sec for k in ['alpha:', 'status: building', 'phase: 1', 'owner: wt-a', 'in_progress: "alpha step 2"']), sec[:900])
expect('S10 step text and row summaries left out', 'filler step' not in sec and 'Alpha summary text' not in sec, sec[:900])
expect('S10 a long next is cut', 'n' * 400 not in sec and 'n' * 150 in sec, sec)
expect('S10 workflow rows listed with a step count', 'audit:' in sec and 'steps: 2' in sec and 'pull counts' not in sec, sec)
expect('S10 last_session in full', 'b' * 300 in sec and 'feature: alpha' in sec, sec[-900:])
expect('S10 other sections still print', section(out, 'git log') == '(not a git repository)', out[-300:])
shutil.rmtree(plain)

# S11. `row <name>` prints one row with all its steps; an unknown row exits 1 and names the rows.
plain = tempfile.mkdtemp()
write(f'{plain}/.continuity/feature-status.yml', BIG)
rc, out = state(plain, 'row', 'beta')
expect('S11 row prints that row in full', rc == 0 and out.startswith('  beta:') and 'block two' in out and 'n' * 400 in out, out[:300])
expect('S11 row prints nothing of its neighbours', 'filler step' not in out and 'gamma' not in out and 'alpha' not in out, out[:300])
rc, out = state(plain, 'row', 'audit')
expect('S11 workflow rows are readable too', rc == 0 and 'write report' in out and 'last_session' not in out, out)
rc, out = state(plain, 'row', 'nope')
expect('S11 unknown row exits 1 and lists the rows', rc == 1 and 'alpha' in out and 'audit' in out and 'filler' not in out, out)
rc, out = state(plain, 'row')
expect('S11 row with no name is a usage error', rc == 3 and 'usage' in out, out)

# S12. Gotchas: a large board shows the first line of each; `gotchas` prints them in full.
rc, out = state(plain)
sec = section(out, 'feature-status.yml')
expect('S12 gotcha count and first lines', '2 entries' in sec and 'Short gotcha one' in sec and 'Folded gotcha whose first line is here' in sec, sec[-500:])
expect('S12 gotcha bodies left out', 'g' * 300 not in sec, sec[-500:])
rc, out = state(plain, 'gotchas')
expect('S12 gotchas in full on request', rc == 0 and 'g' * 300 in out and 'last_session' not in out and 'did things' not in out, out)
shutil.rmtree(plain)

# S13. A board under the limit prints exactly as before, byte for byte.
plain = tempfile.mkdtemp()
SMALL = big_board(pad=2)
write(f'{plain}/.continuity/feature-status.yml', SMALL)
rc, out = state(plain)
expect('S13 small board verbatim', '--- feature-status.yml\n' + SMALL + '--- waiting\n' in out and 'SUMMARISED' not in out, out[:300])
shutil.rmtree(plain)

# S14. A stale checkout summarises origin's board, and `row` reads the same source.
root, remote, clone, wt = setup()
write(f'{clone}/.continuity/feature-status.yml', BIG)
git(clone, 'add', '-A'); git(clone, 'commit', '-qm', 'peer big board'); git(clone, 'push', '-q', 'origin', 'master')
rc, out = state(wt)
sec = section(out, 'feature-status.yml')
expect('S14 origin board summarised', 'board: origin/master' in out and 'SUMMARISED' in sec and 'next_steps: 32 open, 31 done' in sec, out[:500])
rc, out = state(wt, 'row', 'beta')
expect('S14 row reads origin', rc == 0 and 'block two' in out, out[:300])
shutil.rmtree(root)

# S15. A cut never lands inside a character.
plain = tempfile.mkdtemp()
write(f'{plain}/.continuity/feature-status.yml',
      'features:\n  a:\n    next: "' + 'é—·' * 200 + '"\n' + ''.join(f'  r{i}:\n    next: "{"z" * 300}"\n' for i in range(80)))
r = subprocess.run([STATE], cwd=plain, env=ENV, capture_output=True)
try:
    r.stdout.decode('utf-8'); ok = True
except UnicodeDecodeError as e:
    ok = False
expect('S15 summary is valid UTF-8', ok and b'SUMMARISED' in r.stdout, r.stdout[:300])
shutil.rmtree(plain)

# S16. A milestone's claims show as a count in the summary, and in full through `row`.
plain = tempfile.mkdtemp()
CLAIMS = ('  launch:\n    kind: milestone\n    status: building\n    claims:\n'
          '      - { text: "claim one text", status: true, evidence: "seen" }\n'
          '      - { text: "claim two text", status: false }\n'
          '      - text: "claim three text"\n        status: unknown\n')
write(f'{plain}/.continuity/feature-status.yml', BIG.replace('workflows:\n', CLAIMS + 'workflows:\n'))
rc, out = state(plain)
sec = section(out, 'feature-status.yml')
expect('S16 claims counted by status', 'claims: 3 (1 true, 1 false, 1 unknown)' in sec and 'kind: milestone' in sec, sec[-1200:])
expect('S16 claim text left out of the summary', 'claim one text' not in sec, sec[-1200:])
rc, out = state(plain, 'row', 'launch')
expect('S16 row shows the claims in full', rc == 0 and 'claim three text' in out and 'evidence: "seen"' in out, out)
shutil.rmtree(plain)

# S17. A workflow row keeps its summary in the summarised board; startup's picker shows it.
plain = tempfile.mkdtemp()
write(f'{plain}/.continuity/feature-status.yml', BIG)
rc, out = state(plain)
sec = section(out, 'feature-status.yml')
expect('S17 workflow summary kept, feature summary still left out', 'summary: "Weekly audit"' in sec and 'Alpha summary text' not in sec, sec[-900:])
shutil.rmtree(plain)

# S18. A summarised board keeps its areas (each one's open question) and each initiative's area, size and aspiration.
plain = tempfile.mkdtemp()
AREA_BIG = big_board().replace('features:\n', 'areas:\n  - name: Core\n    what: The heart of it.\n    open_question: "What is the core for?"\n\nfeatures:\n', 1) \
                      .replace('    status: building\n    phase: 1\n', '    status: building\n    phase: 1\n    area: Core\n    size: L\n    aspiration: "Alpha does its job."\n    inferred: [size]\n', 1)
write(f'{plain}/.continuity/feature-status.yml', AREA_BIG)
rc, out = state(plain)
sec = section(out, 'feature-status.yml')
expect('S18 summarised', 'SUMMARISED' in sec, sec[:300])
expect('S18 areas and open question kept', 'name: Core' in sec and 'What is the core for?' in sec, sec[:900])
expect('S18 initiative area, size, aspiration, inferred kept',
       all(x in sec for x in ('area: Core', 'size: L', 'aspiration: "Alpha does its job."', 'inferred: [size]')), sec[:1200])
shutil.rmtree(plain)

# W. The waiting section: questions a past session left for the user, whether that session can
#    be reopened, and what the user said in it after its last save.
import json
SAVED = '2026-12-20T14:27:42Z'
ASK = '      - { step: "Decide", gate: "decision: build the pilot?", done: false }\n      - { step: "Size", gate: "decision: their count?", done: false }\n      - { step: "Build", done: false }\n'


def wrow(name, sid, checkout, saved=SAVED, steps=ASK):
    return f'  {name}:\n    status: building\n    next_steps:\n{steps}    asked: {{session: "{sid}", checkout: "{checkout}", saved: {saved}}}\n'


def said(kind, text, at, **kw):
    r = {'type': kind, 'timestamp': at, 'message': {'role': kind, 'content': [{'type': 'text', 'text': text}]}, **kw}
    if kind == 'user': r.setdefault('origin', {'kind': 'human'})
    return json.dumps(r) + '\n'


def transcript(root, sid, text, folder='-repo-bake', cwd=None):
    cwd = cwd or f'{root}/repo/.claude/worktrees/bake'
    text = ''.join(json.dumps({'cwd': cwd, **json.loads(l)}) + '\n' for l in text.splitlines())
    write(f'{root}/claude/projects/{folder}/{sid}.jsonl', text)


def wsetup(rows, filler=''):
    """A repo whose agent worktree `bake` holds an ended session, plus a Claude config dir and an agent-spawn."""
    root = os.path.realpath(tempfile.mkdtemp()); repo = f'{root}/repo'; os.makedirs(repo)
    git(repo, 'init', '-q', '-b', 'main')
    write(f'{repo}/.continuity/feature-status.yml', 'features:\n' + rows + filler)
    git(repo, 'add', '-A'); git(repo, 'commit', '-qm', 'init')
    git(repo, 'worktree', 'add', '-q', '-b', 'bake', f'{repo}/.claude/worktrees/bake')
    write(f'{root}/bin/agent-spawn', '#!/bin/sh\nexit 0\n'); os.chmod(f'{root}/bin/agent-spawn', 0o755)
    os.makedirs(f'{root}/claude/sessions')
    return root, repo


def wstate(root, cwd, *args, sid='me', path=None):
    env = dict(ENV, CLAUDE_CONFIG_DIR=f'{root}/claude', CLAUDE_CODE_SESSION_ID=sid, PATH=path or f'{root}/bin:' + ENV['PATH'])
    r = subprocess.run([STATE, *args], cwd=cwd, env=env, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def live(root, sid, cwd, pid=None, start=None):
    pid = pid or os.getpid()
    start = start or subprocess.run(['ps', '-o', 'lstart=', '-p', str(pid)], env=dict(os.environ, TZ='UTC', LC_ALL='C'), capture_output=True, text=True).stdout.strip()
    write(f'{root}/claude/sessions/{pid}.json', json.dumps({'sessionId': sid, 'pid': pid, 'procStart': start, 'cwd': cwd, 'kind': 'interactive', 'name': 'bake 12-14'}))


TALK = (said('user', 'before the save', '2026-12-20T14:00:00.000Z')
        + said('assistant', 'Saved. Build the pilot?', '2026-12-20T14:27:50.000Z')
        + said('user', 'too many for Tokyo', '2026-12-20T15:00:00.000Z')
        + said('user', 'SKILL TEXT', '2026-12-20T15:00:01.000Z', isMeta=True, origin=None)
        + said('user', 'PEER ASKS', '2026-12-20T15:00:02.000Z', isMeta=True, origin={'kind': 'peer'})
        + said('user', '<task-notification>x</task-notification>', '2026-12-20T15:00:03.000Z', origin={'kind': 'task-notification'})
        + said('user', 'SIDE', '2026-12-20T15:00:04.000Z', isSidechain=True)
        + said('assistant', 'Agreed: 29.', '2026-12-20T15:01:00.000Z')
        + said('user', 'use their count', '2026-12-20T15:02:00.000Z'))

# W1. Ended session in a worktree: both questions, how to reopen, and the two late messages.
root, repo = wsetup(wrow('bakeoff', 'old-1', 'bake'))
transcript(root, 'old-1', TALK)
rc, out = wstate(root, repo); sec = section(out, 'waiting')
expect('W1 both questions', rc == 0 and 'bakeoff' in sec and 'build the pilot?' in sec and 'their count?' in sec, out)
expect('W1 ungated step is not a question', 'Build\n' not in sec and '"Build"' not in sec, sec)
expect('W1 ended, reopenable', 'session: ended' in sec and 'reopen: agent-spawn resume bake' in sec, sec)
expect('W1 counts only what the user typed after the save', 'late: 2 message(s)' in sec, sec)
rc, late = wstate(root, repo, 'late', 'bakeoff')
expect('W1 late prints that exchange only', rc == 0 and 'too many for Tokyo' in late and 'Agreed: 29.' in late and 'use their count' in late
       and not any(x in late for x in ('before the save', 'SKILL TEXT', 'PEER ASKS', 'task-notification', 'SIDE')), late)
# W2. A newer conversation in that worktree: agent-spawn would open that one, so no offer.
transcript(root, 'newer', said('user', 'x', '2026-12-21T00:00:00.000Z')); os.utime(f'{root}/claude/projects/-repo-bake/old-1.jsonl', (1, 1))
rc, out = wstate(root, repo); sec = section(out, 'waiting')
expect('W2 no reopen when another conversation is newest', 'session: ended' in sec and 'reopen:' not in sec, sec)
shutil.rmtree(root)

# W3. Still open: say where, offer no second copy. A reused pid doesn't count as open.
root, repo = wsetup(wrow('bakeoff', 'old-1', 'bake')); transcript(root, 'old-1', TALK)
live(root, 'old-1', f'{repo}/.claude/worktrees/bake')
rc, out = wstate(root, repo); sec = section(out, 'waiting')
expect('W3 running, named', 'session: running' in sec and 'bake 12-14' in sec and 'reopen:' not in sec, sec)
live(root, 'old-1', f'{repo}/.claude/worktrees/bake', start='Mon Jan  1 00:00:00 2024')
expect('W3 reused pid is not it', 'session: ended' in section(wstate(root, repo)[1], 'waiting'), '')
# W4. Another session is at work in that worktree: the row is in hand there. This session itself doesn't count.
live(root, 'successor', f'{repo}/.claude/worktrees/bake')
expect('W4 worktree in use', 'session: running' in section(wstate(root, repo)[1], 'waiting'), '')
expect('W4 not by this very session', 'session: ended' in section(wstate(root, repo, sid='successor')[1], 'waiting'), '')
shutil.rmtree(root)

# W5. No transcript here (another machine, or cleaned up); and no agent-spawn: never a reopen.
root, repo = wsetup(wrow('bakeoff', 'old-1', 'bake'))
sec = section(wstate(root, repo)[1], 'waiting')
expect('W5 no transcript', 'session: no transcript here' in sec and 'reopen:' not in sec and 'late:' not in sec, sec)
rc, late = wstate(root, repo, 'late', 'bakeoff')
expect('W5 late says so', rc == 1 and 'no transcript' in late, late)
transcript(root, 'old-1', TALK)
os.remove(f'{root}/bin/agent-spawn')
sec = section(wstate(root, repo, path=f'{root}/bin:/usr/bin:/bin')[1], 'waiting')
expect('W5 no agent-spawn, no reopen', 'session: ended' in sec and 'reopen:' not in sec, sec)
shutil.rmtree(root)

# W6. Three newest shown, the rest counted; a stamp whose gate is gone, or an unstamped gate, is not shown.
rows = ''.join(wrow(f'f{i}', f's{i}', 'repo', saved=f'2026-12-1{i}T00:00:00Z') for i in (1, 4, 2, 3))
rows += wrow('done-one', 's9', 'repo', saved='2026-12-19T00:00:00Z', steps='      - { step: "Build", done: false }\n')
rows += '  unstamped:\n    next_steps:\n' + ASK
root, repo = wsetup(rows, filler='# ' + 'x' * 20000 + '\n')
rc, out = wstate(root, repo); sec = section(out, 'waiting')
names = [l.split()[0] for l in sec.splitlines() if l and not l.startswith(' ')]
expect('W6 newest three, then a count, on a summarised board', 'SUMMARISED' in out and names[:3] == ['f4', 'f3', 'f2'] and '2 more' in sec and 'f1 ' not in sec and 'done-one' not in sec, sec)
shutil.rmtree(root)

# W8. Everything the user said counts, however Claude Code stored it; nothing they didn't say does.
root, repo = wsetup(wrow('bakeoff', 'old-1', 'bake'))
at = '2026-12-20T15:00:%02d.000Z'
transcript(root, 'old-1',
    json.dumps({'type': 'attachment', 'timestamp': at % 1, 'attachment': {'type': 'queued_command', 'commandMode': 'prompt', 'origin': {'kind': 'human'}, 'prompt': 'QUEUED words'}}) + '\n'
    + json.dumps({'type': 'attachment', 'timestamp': at % 2, 'attachment': {'type': 'queued_command', 'commandMode': 'prompt', 'isMeta': True, 'origin': {'kind': 'peer'}, 'prompt': 'QUEUED PEER'}}) + '\n'
    + json.dumps({'type': 'user', 'timestamp': at % 3, 'message': {'content': [{'type': 'tool_result', 'content': 'x'}]}, 'toolUseResult': {'questions': [], 'answers': {'Build it?': 'Yes, build'}}}) + '\n'
    + ''.join(said('user', t, at % 4, origin=None, **k) for t, k in (
        ('[Request interrupted by user]', {}), ('<bash-input>ls</bash-input>', {}), ('<bash-stdout>x</bash-stdout>', {}), ('SUMMARY', {'isCompactSummary': True})))
    + ''.join(said('assistant', f'progress {i}', at % 5) for i in range(60)))
sec = section(wstate(root, repo)[1], 'waiting'); late = wstate(root, repo, 'late', 'bakeoff')[1]
expect('W8 a queued message and a picked answer count, system text does not', 'late: 2 message(s)' in sec, sec)
expect('W8 both print, and survive 60 progress messages', 'QUEUED words' in late and 'Build it?' in late and 'Yes, build' in late
       and not any(x in late for x in ('QUEUED PEER', 'interrupted', 'bash-', 'SUMMARY')), late[:600])
expect('W8 says what it left out', 'left out' in late and 'progress 30' not in late, late[:600])
shutil.rmtree(root)

# W9. The row's owner is at work, though another session wrote the stamp.
root, repo = wsetup(wrow('pilot', 'main-1', 'repo').replace('    asked', '    owner: bake\n    asked'))
transcript(root, 'main-1', TALK, folder='-repo', cwd=repo)
live(root, 'worker', f'{repo}/.claude/worktrees/bake')
sec = section(wstate(root, repo)[1], 'waiting')
expect('W9 live owner means running', 'session: running' in sec, sec)
expect('W9 owner named', 'owner: bake' in sec, sec)
shutil.rmtree(root)

# W10. `claude --worktree` files an agent's transcript under the main folder: a newer main-folder
#      session there doesn't hide it, a newer one of the same worktree does.
root, repo = wsetup(wrow('bakeoff', 'old-1', 'bake'))
transcript(root, 'old-1', TALK, folder='-repo'); os.utime(f'{root}/claude/projects/-repo/old-1.jsonl', (1, 1))
transcript(root, 'mainer', TALK, folder='-repo', cwd=repo)
expect('W10 main-folder session does not hide it', 'reopen: agent-spawn resume bake' in section(wstate(root, repo)[1], 'waiting'), '')
import re
wt_dir = re.sub('[^A-Za-z0-9]', '-', f'{repo}/.claude/worktrees/bake')
transcript(root, 'newer', TALK, folder=wt_dir)
expect('W10 newer conversation in the worktree\'s own folder does', 'reopen:' not in section(wstate(root, repo)[1], 'waiting'), '')
shutil.rmtree(root)

# W11. A board is data: it can't point at another project's conversation, nor put shell text in a command.
root, repo = wsetup(wrow('bakeoff', 'old-1', 'bake') + wrow('x;touch pwned', 'old-2', 'bake; rm x'))
transcript(root, 'old-1', TALK, cwd='/Users/x/other-project'); transcript(root, 'old-2', TALK)
sec = section(wstate(root, repo)[1], 'waiting')
expect('W11 other project: as if absent', 'no transcript here' in sec[sec.index('bakeoff'):] and wstate(root, repo, 'late', 'bakeoff')[0] == 1, sec)
expect('W11 no raw shell text in a command', 'resume bake; rm' not in sec and 'late x;touch' not in sec, sec)
shutil.rmtree(root)

# W12. Claude's closing message is the question as the conversation left it: always printed.
root, repo = wsetup(wrow('bakeoff', 'old-1', 'bake'))
transcript(root, 'old-1', said('user', '60 is too many', at % 1) + ''.join(said('assistant', f'reading {i}', at % 2) for i in range(5)) + said('assistant', 'FINAL: their count instead?', at % 3))
late = wstate(root, repo, 'late', 'bakeoff')[1]
expect('W12 closing message kept', 'FINAL: their count' in late and 'reading 3' not in late, late)
# W13. Bounded, newest kept, and it says so.
transcript(root, 'old-1', ''.join(said('user', f'u{i}. ' + 'x' * 1400, at % 1) + said('assistant', f'a{i}. ' + 'y' * 1400, at % 1) for i in range(80)))
late = wstate(root, repo, 'late', 'bakeoff')[1]
expect('W13 capped at the newest', len(late) < 60000 and 'u79.' in late and 'a79.' in late and 'u2.' not in late and 'older' in late, (len(late), late[:200]))
# W14. Run inside the worktree that asked, agent-spawn would find it already open: no reopen.
sec = section(wstate(root, f'{repo}/.claude/worktrees/bake')[1], 'waiting')
expect('W14 no reopen from inside that worktree', 'session: ended' in sec and 'reopen:' not in sec, sec)
shutil.rmtree(root)
# W15. A worktree kept outside the main folder is still this project.
root, repo = wsetup(wrow('sib', 'old-s', 'sib'))
git(repo, 'worktree', 'add', '-q', '-b', 'sib', f'{root}/sib')
transcript(root, 'old-s', TALK, folder='-sib', cwd=f'{root}/sib')
sec = section(wstate(root, repo)[1], 'waiting')
expect('W15 outside worktree found', 'session: ended' in sec and 'late: 2' in sec, sec)
shutil.rmtree(root)

# W7. Nothing stamped: the section says none, so boards from before this read as they did.
root, repo = wsetup('  unstamped:\n    next_steps:\n' + ASK)
expect('W7 none', section(wstate(root, repo)[1], 'waiting') == '(none)', '')
shutil.rmtree(root)

print('\nFAILED:', fails if fails else 'none')
sys.exit(1 if fails else 0)
