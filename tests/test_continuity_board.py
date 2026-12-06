"""Scenario tests for lib/continuity-board.sh's row writer and the `kind` field.
Run: python3 tests/test_continuity_board.py"""
import os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, 'lib', 'continuity-board.sh')
fails = []


def expect(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name)
    if not ok:
        fails.append(name)
        print('   ', repr(detail)[:600])


def cb(fn, board, *args):
    r = subprocess.run(['bash', '-c', f'. "{LIB}"; {fn} "$@"', 'cb'] + list(args),
                       input=board, capture_output=True, text=True)
    return r.returncode, r.stdout


BOARD = '''features:
  alpha:
    status: building
    next: "Do it"
    next_steps:
      - { step: "One", done: false }

  # beta is the second row; this comment belongs to it
  beta:
    status: planned
    kind: milestone

  gamma:
    status: parked
workflows:
  weekly:
    trigger: "Weekly"
'''

# B1. A new field on a row followed by a blank line and the next row's comment
#     goes inside the row, after its last line, not under the comment.
rc, out = cb('cb_set_field', BOARD, 'alpha', 'kind', 'feature')
want = BOARD.replace('      - { step: "One", done: false }\n',
                     '      - { step: "One", done: false }\n    kind: feature\n')
expect('B1 new field lands inside its row', rc == 0 and out == want, out)

# B2. The last row of a section, followed by the next top-level key.
rc, out = cb('cb_set_field', BOARD, 'gamma', 'kind', 'scaling')
want = BOARD.replace('    status: parked\n', '    status: parked\n    kind: scaling\n')
expect('B2 new field on the last row before workflows:', rc == 0 and out == want, out)

# B3. An existing field is replaced in place; nothing else moves.
rc, out = cb('cb_set_field', BOARD, 'beta', 'kind', 'maintenance')
expect('B3 existing field replaced in place', rc == 0 and out == BOARD.replace('kind: milestone', 'kind: maintenance'), out)

# B4. The last row on the board (no trailing newline after it beyond the file end).
b4 = 'features:\n  only:\n    status: building\n\n# trailing comment\n'
rc, out = cb('cb_set_field', b4, 'only', 'kind', 'feature')
expect('B4 new field before trailing blank and comment', rc == 0 and out == 'features:\n  only:\n    status: building\n    kind: feature\n\n# trailing comment\n', out)

# B5. Removing a field (empty value) keeps the blank line and comment that follow.
rc, out = cb('cb_set_field', BOARD, 'beta', 'kind', '')
expect('B5 field removed, spacing kept', rc == 0 and out == BOARD.replace('    kind: milestone\n', ''), out)

# B6. Replacing a field written as a block list at the field's own indent drops its items.
b6 = 'features:\n  a:\n    status: x\n    inferred:\n    - area\n    - size\n    next: "n"\n'
rc, out = cb('cb_set_field', b6, 'a', 'inferred', '[kind]')
expect('B6 block-list field replaced whole', rc == 0 and out == 'features:\n  a:\n    status: x\n    inferred: [kind]\n    next: "n"\n', out)

# B7. cb_row_head: a row's lines before its first list (steps, claims), for reading its name, summary and next.
rc, out = cb('cb_row_head', 'features:\n  a:\n    status: x\n    summary: >\n      steps: not a field\n    next: "n"\n    next_steps:\n      - { step: "s", done: false }\n    owner: o\n', 'a')
expect('B7 row head stops at the first list field, not at text inside a summary',
       rc == 0 and out == '  a:\n    status: x\n    summary: >\n      steps: not a field\n    next: "n"\n', out)

# K1. The reader reports any kind value on the row record; no kind is empty.
rc, out = cb('cb_facts', BOARD.replace('    status: parked\n', '    status: parked\n    kind: scaling\n'))
rows = {l.split('\t')[2]: l.split('\t')[4] for l in out.splitlines() if l.startswith('row\t')}
expect('K1 kind read per row', rows.get('beta') == 'milestone' and rows.get('gamma') == 'scaling' and rows.get('alpha') == '', rows)

print(f'\n{len(fails)} failed' if fails else '\nall passed')
sys.exit(1 if fails else 0)
