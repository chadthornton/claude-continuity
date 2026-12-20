"""Scenario tests for continuity-save: bare remote + clone + worktree.

Run: python3 tests/test_continuity_save.py   (GIT=/usr/bin/git to pin a git)
"""
import os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVE = os.path.join(ROOT, 'skills', 'wrap-up', 'continuity-save')
GIT = os.environ.get('GIT', shutil.which('git') or '/usr/bin/git')
ENV = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t',
           GIT_COMMITTER_EMAIL='t@t', PATH=os.environ.get('TEST_PATH', os.environ['PATH']))
fails = []


def sh(cwd, *args, check=True):
    r = subprocess.run(args, cwd=cwd, env=ENV, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f'{args} in {cwd}: {r.stdout}{r.stderr}')
    return r


def git(cwd, *a, check=True):
    return sh(cwd, GIT, *a, check=check).stdout.strip()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, 'w').write(text)


def save(cwd, msg='continuity: test'):
    r = sh(cwd, SAVE, '-m', msg, check=False)
    return r.returncode, (r.stdout + r.stderr).strip()


def expect(name, cond, detail=''):
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'\n     {detail}'))
    if not cond:
        fails.append(name)


STATUS = 'settings:\n  push_to_default_branch: {push}\nlast_session:\n  date: 2026-09-25\n  summary: base\nfeatures:\n  a: 1\n'


def setup(push=True):
    root = tempfile.mkdtemp(prefix='cs-')
    remote = os.path.join(root, 'remote.git')
    git(root, 'init', '-q', '--bare', '-b', 'master', remote)
    clone = os.path.join(root, 'clone')
    git(root, 'clone', '-q', remote, clone)
    write(f'{clone}/.continuity/feature-status.yml', STATUS.format(push='true' if push else 'false'))
    write(f'{clone}/.gitignore', '.continuity/last-activity.txt\n')
    write(f'{clone}/app.js', 'v1\n')
    git(clone, 'add', '-A'); git(clone, 'commit', '-q', '-m', 'init'); git(clone, 'push', '-q', 'origin', 'master')
    git(clone, 'remote', 'set-head', 'origin', '-a')
    wt = os.path.join(root, 'wt')
    git(clone, 'worktree', 'add', '-q', '-b', 'feature', wt)
    return root, remote, clone, wt


def remote_file(clone, path):
    git(clone, 'fetch', '-q', 'origin')
    return git(clone, 'show', f'origin/master:{path}', check=False)


def remote_paths_changed(clone, since):
    return git(clone, 'diff', '--name-only', since, 'origin/master').splitlines()


# 1. Feature branch with an unmerged code commit: only .continuity lands on master.
root, remote, clone, wt = setup()
write(f'{wt}/app.js', 'v2-WIP\n'); git(wt, 'commit', '-qam', 'code wip')
write(f'{wt}/.continuity/feature-status.yml', STATUS.format(push='true').replace('summary: base', 'summary: s1'))
write(f'{wt}/.continuity/decisions/a.md', '# a\n')
write(f'{wt}/.continuity/last-activity.txt', 'transient\n')
write(f'{wt}/staged-other.txt', 'x\n'); git(wt, 'add', 'staged-other.txt')
before = git(clone, 'rev-parse', 'origin/master')
rc, out = save(wt)
expect('1 exit 0', rc == 0, out)
expect('1 summary landed on master', 'summary: s1' in remote_file(clone, '.continuity/feature-status.yml'), out)
expect('1 decisions file landed', remote_file(clone, '.continuity/decisions/a.md') == '# a', out)
expect('1 code NOT shipped', remote_file(clone, 'app.js') == 'v1', out)
chg = remote_paths_changed(clone, before)
expect('1 only .continuity changed on master', chg and all(p.startswith('.continuity/') for p in chg), chg)
expect('1 last-activity not committed', 'last-activity' not in git(wt, 'log', '-1', '--name-only'), out)
expect('1 other staged file left staged, uncommitted', 'staged-other.txt' in git(wt, 'diff', '--cached', '--name-only'), out)
expect('1 trailer present', 'Continuity-Source:' in git(clone, 'log', '-1', '--format=%B', 'origin/master'), out)
rc2, out2 = save(wt)
expect('1b rerun is a no-op', rc2 == 0 and 'nothing new' in out2, out2)
shutil.rmtree(root)

# 2. Master moved (another session's unrelated continuity + code) since the branch was cut.
root, remote, clone, wt = setup()
write(f'{clone}/.continuity/decisions/b.md', '# b from peer\n'); write(f'{clone}/app.js', 'v1-master\n')
git(clone, 'add', '-A'); git(clone, 'commit', '-qm', 'peer'); git(clone, 'push', '-q', 'origin', 'master')
write(f'{wt}/.continuity/decisions/a.md', '# a\n')
rc, out = save(wt)
expect('2 exit 0', rc == 0, out)
expect('2 peer file kept', remote_file(clone, '.continuity/decisions/b.md') == '# b from peer', out)
expect('2 ours landed', remote_file(clone, '.continuity/decisions/a.md') == '# a', out)
expect('2 master code untouched', remote_file(clone, 'app.js') == 'v1-master', out)
shutil.rmtree(root)

# 3. Conflict: both sides rewrote last_session.summary — nothing pushed, exit 2.
root, remote, clone, wt = setup()
write(f'{clone}/.continuity/feature-status.yml', STATUS.format(push='true').replace('summary: base', 'summary: PEER'))
git(clone, 'commit', '-qam', 'peer ls'); git(clone, 'push', '-q', 'origin', 'master')
head_before = git(clone, 'rev-parse', 'origin/master')
write(f'{wt}/.continuity/feature-status.yml', STATUS.format(push='true').replace('summary: base', 'summary: OURS'))
rc, out = save(wt)
expect('3 exit 2', rc == 2, out)
expect('3 CONFLICT reported', 'CONFLICT' in out, out)
git(clone, 'fetch', '-q', 'origin')
expect('3 master unchanged', git(clone, 'rev-parse', 'origin/master') == head_before, out)
expect('3 committed on branch', 'OURS' in git(wt, 'show', 'HEAD:.continuity/feature-status.yml'), out)
expect('3 worktree clean', git(wt, 'status', '--porcelain') == '', git(wt, 'status', '--porcelain'))
shutil.rmtree(root)

# 4. Setting absent/false: commit on branch, no push.
root, remote, clone, wt = setup(push=False)
write(f'{wt}/.continuity/decisions/a.md', '# a\n')
head_before = git(clone, 'rev-parse', 'origin/master')
rc, out = save(wt)
expect('4 exit 0', rc == 0, out)
expect('4 says branch only', 'SAVED ON BRANCH ONLY' in out, out)
git(clone, 'fetch', '-q', 'origin')
expect('4 master unchanged', git(clone, 'rev-parse', 'origin/master') == head_before, out)
shutil.rmtree(root)

# 5. On master itself, local master only has the continuity commit.
root, remote, clone, wt = setup()
write(f'{clone}/.continuity/decisions/m.md', '# m\n')
rc, out = save(clone)
expect('5 exit 0', rc == 0, out)
expect('5 landed', remote_file(clone, '.continuity/decisions/m.md') == '# m', out)
expect('5 local master == origin/master', git(clone, 'rev-parse', 'master') == git(clone, 'rev-parse', 'origin/master'), out)
shutil.rmtree(root)

# 6. No remote at all.
root = tempfile.mkdtemp(prefix='cs-')
git(root, 'init', '-q', '-b', 'master')
write(f'{root}/.continuity/feature-status.yml', STATUS.format(push='true'))
rc, out = save(root)
expect('6 exit 0 local only', rc == 0 and 'no origin remote' in out, out)
expect('6 committed', git(root, 'log', '--oneline') != '', out)
shutil.rmtree(root)

# 7. Mixed commit (code + continuity in one commit) is never pushed.
root, remote, clone, wt = setup()
write(f'{wt}/app.js', 'v2\n'); write(f'{wt}/.continuity/decisions/x.md', '# x\n')
git(wt, 'add', '-A'); git(wt, 'commit', '-qm', 'mixed')
head_before = git(clone, 'rev-parse', 'origin/master')
rc, out = save(wt)
expect('7 skipped note', 'skipped commits that mix code' in out, out)
git(clone, 'fetch', '-q', 'origin')
expect('7 master unchanged', git(clone, 'rev-parse', 'origin/master') == head_before, out)
shutil.rmtree(root)

# 8. away.md rides only on the branch: never committed by save, never landed.
root, remote, clone, wt = setup()
write(f'{wt}/.continuity/away.md', '<away>brief</away>\n')
write(f'{wt}/.continuity/decisions/a.md', '# a\n')
rc, out = save(wt)
expect('8 exit 0', rc == 0, out)
expect('8 decisions landed', remote_file(clone, '.continuity/decisions/a.md') == '# a', out)
expect('8 away.md not on master', remote_file(clone, '.continuity/away.md') == '', out)
expect('8 away.md left uncommitted', '?? .continuity/away.md' in git(wt, 'status', '--porcelain'), git(wt, 'status', '--porcelain'))
# 8b. a continuity-only commit that also touches away.md is treated as mixed: never landed
git(wt, 'add', '.continuity/away.md')
write(f'{wt}/.continuity/decisions/b.md', '# b\n'); git(wt, 'add', '.continuity/decisions/b.md')
git(wt, 'commit', '-qm', 'hand commit with away.md')
rc, out = save(wt)
expect('8b skipped as mixed', 'skipped commits that mix code' in out, out)
expect('8b away.md still not on master', remote_file(clone, '.continuity/away.md') == '', out)
shutil.rmtree(root)

# 9. --resolve grafts .continuity/ without away.md.
root, remote, clone, wt = setup()
write(f'{wt}/.continuity/away.md', '<away>brief</away>\n'); git(wt, 'add', '-f', '.continuity/away.md')
git(wt, 'commit', '-qm', 'wip(away): x')
write(f'{wt}/.continuity/decisions/r.md', '# r\n')
r = subprocess.run([SAVE, '--resolve', '-m', 'continuity: resolve'], cwd=wt, env=ENV, capture_output=True, text=True)
expect('9 resolve exit 0', r.returncode == 0, r.stdout + r.stderr)
expect('9 resolve landed decisions', remote_file(clone, '.continuity/decisions/r.md') == '# r', r.stdout)
expect('9 resolve left away.md off master', remote_file(clone, '.continuity/away.md') == '', r.stdout)
shutil.rmtree(root)

# 10. The PR-conflict case from example-app: the branch saved, then master's board
#     moved on. After the branch's next save it must match master, so a PR merges clean.
def pr_merges_clean(clone):
    git(clone, 'fetch', '-q', 'origin')
    r = subprocess.run([GIT, 'merge-tree', '--write-tree', 'origin/master', 'origin/feature'], cwd=clone, env=ENV, capture_output=True, text=True)
    return r.returncode == 0, r.stdout
root, remote, clone, wt = setup()
write(f'{wt}/app.js', 'feature code\n'); git(wt, 'commit', '-qam', 'feature code')
write(f'{wt}/.continuity/feature-status.yml', STATUS.format(push='true').replace('summary: base', 'summary: s1'))
rc, out = save(wt)
expect('10 first save landed', rc == 0 and 'landed' in out, out)
git(clone, 'pull', '-q', 'origin', 'master')
write(f'{clone}/.continuity/feature-status.yml', STATUS.format(push='true').replace('summary: base', 'summary: PEER'))
git(clone, 'commit', '-qam', 'peer moves the board'); git(clone, 'push', '-q', 'origin', 'master')
write(f'{wt}/.continuity/decisions/b.md', '# b\n')
rc, out = save(wt)
expect('10 second save exit 0', rc == 0, out)
git(wt, 'push', '-q', 'origin', 'feature')          # the user pushes the branch for a PR
ok, detail = pr_merges_clean(clone)
expect('10 PR merges clean after the save', ok, detail)
expect('10 branch .continuity == master .continuity',
       git(wt, 'rev-parse', 'HEAD:.continuity') == git(clone, 'rev-parse', 'origin/master:.continuity'), out)
expect('10 sync commit carries the trailer', 'Continuity-Sync:' in git(wt, 'log', '-1', '--format=%B'), git(wt, 'log', '-1', '--format=%B'))
expect('10 code untouched on master', remote_file(clone, 'app.js') == 'v1', out)
# 11. The sync commit is never landed again, nor flagged.
head_before = git(clone, 'rev-parse', 'origin/master')
rc, out = save(wt)
expect('11 rerun lands nothing new', rc == 0 and 'nothing new' in out, out)
git(clone, 'fetch', '-q', 'origin')
expect('11 master unchanged', git(clone, 'rev-parse', 'origin/master') == head_before, out)
r = subprocess.run(['bash', os.path.join(ROOT, 'hooks', 'worktree-remove.sh')], input='{"worktree_path": "%s"}' % wt, env=ENV, capture_output=True, text=True)
expect('11 worktree-remove allows', r.returncode == 0, r.stderr)
r = subprocess.run(['bash', os.path.join(ROOT, 'hooks', 'session-start.sh')], input='{"cwd": "%s"}' % clone, env=ENV, capture_output=True, text=True)
expect('11 session-start silent', r.stdout.strip() == '', r.stdout)
shutil.rmtree(root)

# 12. A skipped mixed commit blocks the sync, so its .continuity edits aren't dropped.
root, remote, clone, wt = setup()
write(f'{wt}/app.js', 'v2\n'); write(f'{wt}/.continuity/decisions/mixed.md', '# mixed\n')
git(wt, 'add', '-A'); git(wt, 'commit', '-qm', 'mixed')
write(f'{wt}/.continuity/decisions/c.md', '# c\n')
rc, out = save(wt)
expect('12 mixed file kept on branch', os.path.exists(f'{wt}/.continuity/decisions/mixed.md'), out)
expect('12 no sync commit on the branch', git(wt, 'log', '--grep=Continuity-Sync', '--format=%h', 'origin/master..HEAD') == '', out)
shutil.rmtree(root)

# 13. On the default branch itself there is nothing to sync.
root, remote, clone, wt = setup()
write(f'{clone}/.continuity/decisions/d.md', '# d\n')
rc, out = save(clone)
expect('13 no sync commit on master', rc == 0 and git(clone, 'log', '--grep=Continuity-Sync', '--format=%h') == '', out)
shutil.rmtree(root)

# 14. Merging origin/master into the branch (the usual PR fix) must not disable the sync.
root, remote, clone, wt = setup()
write(f'{wt}/.continuity/feature-status.yml', STATUS.format(push='true').replace('summary: base', 'summary: s1'))
rc, out = save(wt)
git(clone, 'pull', '-q', 'origin', 'master')
write(f'{clone}/.continuity/decisions/p.md', '# peer\n'); write(f'{clone}/lib.js', 'peer code\n')
git(clone, 'add', '-A'); git(clone, 'commit', '-qm', 'peer'); git(clone, 'push', '-q', 'origin', 'master')
write(f'{wt}/.continuity/decisions/f.md', '# f, committed but not yet landed\n'); git(wt, 'add', '-A'); git(wt, 'commit', '-qm', 'continuity: f')
git(wt, 'fetch', '-q', 'origin'); git(wt, 'merge', '-q', '--no-edit', 'origin/master')
write(f'{wt}/.continuity/decisions/e.md', '# e\n')
rc, out = save(wt)
expect('14 merge not reported as mixed', 'skipped commits' not in out, out)
expect('14 branch synced with master', git(wt, 'rev-parse', 'HEAD:.continuity') == git(wt, 'rev-parse', 'origin/master:.continuity'), out)
shutil.rmtree(root)

# 15. While /away's brief is on the branch, no sync (it would widen /back's replay).
root, remote, clone, wt = setup()
write(f'{wt}/.continuity/away.md', '<away/>\n'); git(wt, 'add', '-f', '.continuity/away.md'); git(wt, 'commit', '-qm', 'wip(away): x')
git(clone, 'pull', '-q', 'origin', 'master')
write(f'{clone}/.continuity/decisions/p.md', '# peer\n'); git(clone, 'add', '-A'); git(clone, 'commit', '-qm', 'peer'); git(clone, 'push', '-q', 'origin', 'master')
write(f'{wt}/.continuity/feature-status.yml', STATUS.format(push='true').replace('summary: base', 'summary: away'))
rc, out = save(wt)
expect('15 marker landed', rc == 0 and 'landed' in out, out)
expect('15 no sync while away', git(wt, 'log', '--grep=Continuity-Sync', '--format=%h', 'origin/master..HEAD') == '', out)
shutil.rmtree(root)

# 16. Moving a code file into .continuity/ is a code change: it must never land.
root, remote, clone, wt = setup()
git(wt, 'mv', 'app.js', '.continuity/app.js'); git(wt, 'commit', '-qm', 'move app.js into continuity')
write(f'{wt}/.continuity/decisions/r.md', '# r\n')
rc, out = save(wt)
expect('16 app.js still on master', remote_file(clone, 'app.js') == 'v1', out)
expect('16 the move was held back as mixed', 'skipped commits' in out, out)
shutil.rmtree(root)

# 17. --land: no opt-in, a feature branch with code — the board lands, the code doesn't.
#     (A relay spawns its agent from origin/<default>; a board left on the branch is invisible to it.)
root, remote, clone, wt = setup(push=False)
write(f'{wt}/app.js', 'v2-WIP\n'); git(wt, 'commit', '-qam', 'code wip')
write(f'{wt}/.continuity/handoffs/a.md', '<handoff/>\n')
before = git(clone, 'rev-parse', 'origin/master')
r = sh(wt, SAVE, '--land', '-m', 'continuity: relay a', check=False); rc, out = r.returncode, (r.stdout + r.stderr).strip()
expect('17 exit 0', rc == 0, out)
expect('17 first line says landed', out.splitlines()[0].startswith('SAVED:') and 'landed on origin/master' in out.splitlines()[0], out)
expect('17 handoff on master', remote_file(clone, '.continuity/handoffs/a.md') == '<handoff/>', out)
expect('17 code NOT shipped', remote_file(clone, 'app.js') == 'v1', out)
chg = remote_paths_changed(clone, before)
expect('17 only .continuity changed on master', chg and all(p.startswith('.continuity/') for p in chg), chg)
expect('17 setting not written', 'push_to_default_branch: false' in remote_file(clone, '.continuity/feature-status.yml'), out)
# A plain save afterwards keeps the project's choice: branch only again.
write(f'{wt}/.continuity/decisions/z.md', '# z\n')
rc, out = save(wt)
expect('17b plain save still branch-only', 'SAVED ON BRANCH ONLY' in out, out)
shutil.rmtree(root)

# 18. --land on a conflict: exit 2, nothing pushed.
root, remote, clone, wt = setup(push=False)
write(f'{clone}/.continuity/feature-status.yml', STATUS.format(push='false').replace('summary: base', 'summary: PEER'))
git(clone, 'commit', '-qam', 'peer ls'); git(clone, 'push', '-q', 'origin', 'master')
head_before = git(clone, 'rev-parse', 'origin/master')
write(f'{wt}/.continuity/feature-status.yml', STATUS.format(push='false').replace('summary: base', 'summary: OURS'))
r = sh(wt, SAVE, '--land', check=False); rc, out = r.returncode, (r.stdout + r.stderr).strip()
expect('18 exit 2 CONFLICT', rc == 2 and out.startswith('CONFLICT'), out)
git(clone, 'fetch', '-q', 'origin')
expect('18 master unchanged', git(clone, 'rev-parse', 'origin/master') == head_before, out)
shutil.rmtree(root)

# 19. --land combines with --resolve in either order.
root, remote, clone, wt = setup(push=False)
write(f'{wt}/.continuity/decisions/q.md', '# q\n')
r = sh(wt, SAVE, '--resolve', '--land', check=False); out = (r.stdout + r.stderr).strip()
expect('19 resolve+land landed', r.returncode == 0 and remote_file(clone, '.continuity/decisions/q.md') == '# q', out)
shutil.rmtree(root)

# 20. Flags after -m work too.
root, remote, clone, wt = setup(push=False)
write(f'{wt}/.continuity/decisions/o.md', '# o\n')
r = sh(wt, SAVE, '-m', 'continuity: order', '--land', check=False); out = (r.stdout + r.stderr).strip()
expect('20 -m then --land lands', r.returncode == 0 and remote_file(clone, '.continuity/decisions/o.md') == '# o', out)
shutil.rmtree(root)

# 21-24. Kinds on save: rows without a kind get an inferred one, best-effort.
KBOARD = 'settings:\n  push_to_default_branch: true\nfeatures:\n  login:\n    status: building\n    next: "Fix the session bug"\n  rolled:\n    kind: feature\n    status: planned\n'

# 21. A save gives a kindless row its kind in the same commit; the note comes after the status line.
root, remote, clone, wt = setup()
write(f'{wt}/.continuity/feature-status.yml', KBOARD)
rc, out = save(wt)
board = remote_file(clone, '.continuity/feature-status.yml')
lines = out.splitlines()
expect('21 saved, kind landed with the save', rc == 0 and '    kind: maintenance\n    inferred: [kind]' in board + '\n' and board.count('kind:') == 2, out + '\n' + board)
expect('21 first line is the status line; the kind note after it',
       lines and lines[0].startswith('SAVED') and any('inferred kind' in l for l in lines[1:]), out)
expect('21 nothing left uncommitted', git(wt, 'status', '--porcelain', '--', '.continuity') == '', git(wt, 'status', '--porcelain'))
shutil.rmtree(root)

# 22. --resolve adds no kinds (it lands the hand-merged board as-is).
root, remote, clone, wt = setup()
write(f'{wt}/.continuity/feature-status.yml', KBOARD)
r = sh(wt, SAVE, '--resolve', check=False); out = (r.stdout + r.stderr).strip()
expect('22 --resolve: no kind written', r.returncode == 0 and 'inferred' not in remote_file(clone, '.continuity/feature-status.yml') and 'inferred kind' not in out, out)
shutil.rmtree(root)

# 23. A backfill that fails (here: scribbles on the board, then exits 1) never fails the save
#     and never leaves its edit behind.
root, remote, clone, wt = setup()
write(f'{wt}/.continuity/feature-status.yml', KBOARD)
bad = os.path.join(root, 'bad-backfill')
write(bad, '#!/bin/bash\necho garbage >> .continuity/feature-status.yml\nexit 1\n'); os.chmod(bad, 0o755)
r = subprocess.run([SAVE, '-m', 'continuity: t'], cwd=wt, env=dict(ENV, CONTINUITY_SAVE_KIND_BACKFILL=bad), capture_output=True, text=True)
out = (r.stdout + r.stderr).strip()
expect('23 save succeeds, board as written, note says kinds were not added',
       r.returncode == 0 and out.startswith('SAVED') and remote_file(clone, '.continuity/feature-status.yml') + '\n' == KBOARD and 'kinds not added' in out, out)
shutil.rmtree(root)

# 24. A board with nothing to add prints no note.
root, remote, clone, wt = setup()
write(f'{wt}/.continuity/feature-status.yml', KBOARD.replace('    status: building\n', '    kind: feature\n    status: building\n'))
rc, out = save(wt)
expect('24 no kindless rows: no note', rc == 0 and 'kind' not in out, out)
shutil.rmtree(root)

# 25. A board behind origin (a peer landed a board save this checkout hasn't fetched) gets no
#     kinds: its stale rows would conflict with the peer's when the save lands.
root, remote, clone, wt = setup()
write(f'{clone}/.continuity/feature-status.yml', KBOARD); git(clone, 'add', '-A'); git(clone, 'commit', '-qm', 'continuity: kb'); git(clone, 'push', '-q', 'origin', 'master')
git(wt, 'merge', '-q', 'origin/master')
peer = os.path.join(root, 'peer'); git(root, 'clone', '-q', remote, peer)
write(f'{peer}/.continuity/feature-status.yml', KBOARD.replace('Fix the session bug', 'Fix the login bug'))
git(peer, 'commit', '-qam', 'continuity: peer edit'); git(peer, 'push', '-q', 'origin', 'master')
write(f'{wt}/.continuity/decisions/d.md', '# d\n')
rc, out = save(wt)
expect('25 behind origin: no kinds added, save not a conflict',
       rc == 0 and 'inferred' not in open(f'{wt}/.continuity/feature-status.yml').read() and 'inferred kind' not in out, out)
shutil.rmtree(root)

# 26. A commit that fails after the kind step leaves no kind lines behind and claims none.
root, remote, clone, wt = setup()
write(f'{wt}/.continuity/feature-status.yml', KBOARD)
hook = os.path.join(git(clone, 'rev-parse', '--git-common-dir') if os.path.isabs(git(clone, 'rev-parse', '--git-common-dir')) else os.path.join(clone, git(clone, 'rev-parse', '--git-common-dir')), 'hooks', 'pre-commit')
write(hook, '#!/bin/bash\nexit 1\n'); os.chmod(hook, 0o755)
rc, out = save(wt)
expect('26 commit failed: board back to what the session wrote, no kind note',
       rc != 0 and open(f'{wt}/.continuity/feature-status.yml').read() == KBOARD and 'inferred kind' not in out, out)
shutil.rmtree(root)

# 27. A refusal names its reason.
root, remote, clone, wt = setup()
write(f'{wt}/.continuity/feature-status.yml', KBOARD)
bad = os.path.join(root, 'refuse')
write(bad, '#!/bin/bash\necho "CHANGED MORE THAN KIND: x" >&2\nexit 1\n'); os.chmod(bad, 0o755)
r = subprocess.run([SAVE, '-m', 'continuity: t'], cwd=wt, env=dict(ENV, CONTINUITY_SAVE_KIND_BACKFILL=bad), capture_output=True, text=True)
expect('27 refusal note carries the reason', 'CHANGED MORE THAN KIND' in r.stdout, r.stdout + r.stderr)
shutil.rmtree(root)

# 28. Called by a relative path from a subfolder, the kind step still runs.
root, remote, clone, wt = setup()
write(f'{wt}/.continuity/feature-status.yml', KBOARD)
os.makedirs(f'{wt}/sub')
rel = os.path.relpath(os.path.realpath(SAVE), os.path.realpath(f'{wt}/sub'))
r = subprocess.run([rel, '-m', 'continuity: t'], cwd=os.path.realpath(f'{wt}/sub'), env=ENV, capture_output=True, text=True)
expect('28 relative path from a subfolder: kinds added', 'inferred kind' in r.stdout, r.stdout + r.stderr)
shutil.rmtree(root)

# 29-36. The `asked` stamp: a save that leaves a feature waiting on the user records which
#        session asked, so /startup can lead back to it.
def board(summary='base', steps='', feature='pilot', extra='', push='true'):
    return (f'settings:\n  push_to_default_branch: {push}\nfeatures:\n  pilot:\n    status: building\n    kind: feature\n{extra}'
            f'    next_steps:\n{steps}  other:\n    status: building\n    kind: feature\n    next_steps:\n{GATED}'
            f'last_session:\n  date: 2026-12-20\n  feature: {feature}\n  summary: "{summary}"\n')


GATED = '      - { step: "Decide", gate: "decision: build it?", done: false }\n'
OPEN = '      - { step: "Build it", done: false }\n'
BOARD = '.continuity/feature-status.yml'


def ssave(cwd, sid, *args):
    env = dict(ENV); env.pop('CLAUDE_CODE_SESSION_ID', None)
    if sid: env['CLAUDE_CODE_SESSION_ID'] = sid
    r = subprocess.run([SAVE, '-m', 'continuity: t', *args], cwd=cwd, env=env, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


def asked(text):
    return [l.strip() for l in text.splitlines() if l.strip().startswith('asked:')]


def board_setup(**kw):
    root, remote, clone, wt = setup()
    write(f'{clone}/{BOARD}', board(**kw)); git(clone, 'commit', '-qam', 'board'); git(clone, 'push', '-q', 'origin', 'master')
    git(wt, 'merge', '-q', 'origin/master')
    return root, remote, clone, wt


# 29. Gated next step: session, checkout and time land with the save, on that row only.
root, remote, clone, wt = board_setup(steps=OPEN)
write(f'{wt}/{BOARD}', board('asks', GATED))
rc, out = ssave(wt, 'sess-1')
got = asked(remote_file(clone, BOARD))
expect('29 stamped and landed', rc == 0 and len(got) == 1 and re.fullmatch(
    r'asked: \{session: "sess-1", checkout: "wt", saved: \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\}', got[0]), (out, got))
expect('29 status line is still first', out.startswith('SAVED:'), out)
# 30. The same session saves something else without touching last_session: the stamp stands.
write(f'{wt}/.continuity/decisions/x.md', '# x\n')
rc, out = ssave(wt, 'sess-2')
expect('30 a save that is not this feature\'s session save leaves the stamp', asked(remote_file(clone, BOARD)) == got, out)
# 31. Answered: the next step is open work, so the stamp goes.
write(f'{wt}/{BOARD}', open(f'{wt}/{BOARD}').read().replace(GATED, OPEN, 1).replace('"asks"', '"answered"'))
rc, out = ssave(wt, 'sess-2')
expect('31 cleared when no longer waiting', rc == 0 and 'answered' in remote_file(clone, BOARD) and asked(remote_file(clone, BOARD)) == [], remote_file(clone, BOARD))
shutil.rmtree(root)

# 32. Outside a Claude session there is nothing to lead back to: no stamp, and the save works.
root, remote, clone, wt = board_setup(steps=OPEN)
write(f'{wt}/{BOARD}', board('asks', GATED))
rc, out = ssave(wt, None)
expect('32 no session id, no stamp', rc == 0 and 'asks' in remote_file(clone, BOARD) and asked(remote_file(clone, BOARD)) == [], out)
shutil.rmtree(root)

# 33. A board taken over from origin carries another session's last_session: not ours to stamp.
root, remote, clone, wt = board_setup(steps=OPEN)
write(f'{clone}/{BOARD}', board('peer asks', GATED)); git(clone, 'commit', '-qam', 'peer'); git(clone, 'push', '-q', 'origin', 'master')
git(wt, 'fetch', '-q', 'origin'); git(wt, 'restore', '--source=origin/master', '--staged', '--worktree', '--', '.continuity')
write(f'{wt}/.continuity/decisions/y.md', '# y\n')
rc, out = ssave(wt, 'sess-9')
expect('33 another session\'s question is not stamped as ours', rc == 0 and asked(remote_file(clone, BOARD)) == [], out)
shutil.rmtree(root)

# 34. --resolve after a conflict still records the session (the hand-merged row would lose it).
root, remote, clone, wt = board_setup(steps=OPEN)
write(f'{clone}/{BOARD}', board('peer', OPEN, feature='other')); git(clone, 'commit', '-qam', 'peer'); git(clone, 'push', '-q', 'origin', 'master')
write(f'{wt}/{BOARD}', board('asks', GATED))
rc, out = ssave(wt, 'sess-1')
expect('34 conflicts first', rc == 2, out)
git(wt, 'restore', '--source=origin/master', '--staged', '--worktree', '--', '.continuity')
write(f'{wt}/{BOARD}', board('asks', GATED))
rc, out = ssave(wt, 'sess-1', '--resolve')
expect('34 resolved board is stamped', rc == 0 and len(asked(remote_file(clone, BOARD))) == 1, (out, remote_file(clone, BOARD)))
shutil.rmtree(root)

# 35. A commit that fails leaves no stamp behind.
root, remote, clone, wt = board_setup(steps=OPEN)
write(f'{wt}/{BOARD}', board('asks', GATED))
hook = os.path.join(clone, '.git', 'hooks', 'pre-commit'); write(hook, '#!/bin/sh\nexit 1\n'); os.chmod(hook, 0o755)
rc, out = ssave(wt, 'sess-1')
expect('35 failed commit, board as the session left it', rc == 3 and open(f'{wt}/{BOARD}').read() == board('asks', GATED), out)
shutil.rmtree(root)

# 36. A board this can't follow is saved as it is.
root, remote, clone, wt = board_setup(steps=OPEN)
odd = board('asks', '      - { step: "Decide, gate: approval, done: false }\n')
write(f'{wt}/{BOARD}', odd)
rc, out = ssave(wt, 'sess-1')
expect('36 unreadable steps: no stamp, nothing else changed', rc == 0 and remote_file(clone, BOARD) == odd.strip(), out)
shutil.rmtree(root)

# 37. A board with no newline at its end is stamped like any other.
root, remote, clone, wt = board_setup(steps=OPEN)
write(f'{wt}/{BOARD}', board('asks', GATED).rstrip('\n'))
rc, out = ssave(wt, 'sess-1')
expect('37 no final newline, still stamped', rc == 0 and len(asked(remote_file(clone, BOARD))) == 1, out)
shutil.rmtree(root)

# 38. A session that changes another feature's question is the one that asked it; one that
#     answers it clears the stamp. last_session names neither.
root, remote, clone, wt = board_setup(steps=OPEN)
write(f'{wt}/{BOARD}', board('asks', GATED)); ssave(wt, 'sess-1')
b = open(f'{wt}/{BOARD}').read()
write(f'{wt}/{BOARD}', b.replace('build it?', 'build it in Rust?', 1).replace('feature: pilot', 'feature: other').replace('"asks"', '"s2"'))
rc, out = ssave(wt, 'sess-2')
row = remote_file(clone, BOARD).split('  other:')[0]
expect('38 changed question carries the session that changed it', rc == 0 and 'Rust' in row and 'sess-2' in row and 'sess-1' not in row, row)
b = open(f'{wt}/{BOARD}').read()
write(f'{wt}/{BOARD}', b.replace('      - { step: "Decide", gate: "decision: build it in Rust?", done: false }\n', OPEN).replace('"s2"', '"s3"'))
rc, out = ssave(wt, 'sess-3')
row = remote_file(clone, BOARD).split('  other:')[0]
expect('38 answered elsewhere: cleared', rc == 0 and 'Build it' in row and 'asked:' not in row, row)
shutil.rmtree(root)

# 39. A question the board reader can't follow is not an answered one: its stamp stays.
root, remote, clone, wt = board_setup(steps=OPEN)
write(f'{wt}/{BOARD}', board('asks', GATED)); ssave(wt, 'sess-1')
b = open(f'{wt}/{BOARD}').read()
write(f'{wt}/{BOARD}', b.replace(GATED, '      - step: "Decide"\n        gate: >-\n          decision: build it,\n          or stop?\n        done: false\n', 1).replace('feature: pilot', 'feature: other'))
rc, out = ssave(wt, 'sess-2')
row = remote_file(clone, BOARD).split('  other:')[0]
expect('39 unreadable steps keep the stamp', rc == 0 and 'or stop?' in row and 'sess-1' in row, row)
shutil.rmtree(root)

print('\nFAILED:', fails if fails else 'none')
sys.exit(1 if fails else 0)
