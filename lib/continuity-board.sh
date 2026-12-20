# continuity-board.sh — the one place that knows how feature-status.yml is laid
# out. Sourced by continuity-state and continuity-audit; anything else that
# needs a row, a step count or the gotchas should call these rather than parse
# the file again.
#
# There is no YAML parser to rely on, so the board is read line by line:
# top-level keys at column 0, rows one level under `features:` / `workflows:`,
# a row's fields one level under the row. Each function reads the board on stdin.
#
#   cb_summary [cut]  the board with the bulk left out: per row its short fields
#                     (lines over <cut> bytes cut), `next_steps` / `steps` /
#                     `claims` as counts, no `summary` / `artifacts` on feature rows; other top-level blocks
#                     in full; each gotcha as its first 100 bytes
#   cb_row <name>     one row's block, verbatim. Exit 1 when there is no such row
#   cb_names          row names, one per line
#   cb_gotchas        the top-level `gotchas:` block, verbatim
#   cb_row_head <name> the row up to its first list field (see below)
#   cb_blocks         one line per row: section, name, the row block with its
#                     lines joined by \001 (to compare two versions of a board)
#   cb_facts          tab-separated records, one per line:
#                       row     section name status kind serves open done readable has_next_steps has_steps claims_readable
#                       gated   section name step gate  (open steps that carry a gate)
#                       ask     section name step gate  (the gated steps before any ungated open
#                               one: what the row waits on the user for right now)
#                       asked   section name session checkout saved   (the `asked:` stamp
#                               continuity-save writes on a row that waits)
#                       claim   section name status text evidence waits_on   (status: true|false|unknown)
#                       pr      section name number     (each "PR #N" a row mentions)
#                       gotcha  first-line head last-line relearned
#                               (relearned: comma list of the dates in its
#                               "(re-learned YYYY-MM-DD)" markers, any line)
#                       gotchalines count
#                       rowx    section name area size aspiration inferred owner   (inferred: comma list)
#                       area    name what open_question   (each item of a top-level `areas:` list)
#                       areasok 1|0   (present only when there is an `areas:` block)
#                       lastreview date   (settings.last_review, when set)
#                       productdoc path   (settings.product_doc, when set)
#                       reviewurl url     (settings.review_url, when set)
#
# A step is done when it carries `done: true` outside a quoted string. A step or
# claim list this reader can't follow (an unclosed quote, a `>` or `|` block, an
# inline list) is `unreadable` (readable = 0), never a guessed number.

CB_AWK='
function ind(s) { match(s, /^ */); return RLENGTH }
function body(s) { sub(/^ +/, "", s); return s }
function clip(s, n,   t) {
  if (length(s) <= n) return s
  t = substr(s, 1, n)
  sub(/[\300-\367][\200-\277]*$/, "", t)        # never end on half a character
  return t " …[cut]"
}
function keyof(s) { s = body(s); sub(/:.*/, "", s); return s }
function pad(n,   s) { s = ""; while (n-- > 0) s = s " "; return s }
function out(s) { if (mode == "summary") print s }
function flat(s) { gsub(/\t/, " ", s); return s }
function unq(s) { gsub(/\\"/, "\"", s); return s }
# the value after "key:", without quotes or a trailing comment
function val(s) {
  sub(/^[^:]*:[ ]*/, "", s)
  if (s ~ /^"/) { if (match(s, /^"([^"\\]|\\.)*"/)) s = substr(s, 2, RLENGTH - 2); return unq(s) }
  sub(/[ ]+#.*$/, "", s); gsub(/^ +| +$/, "", s)
  if (s ~ /^\047.*\047$/) s = substr(s, 2, length(s) - 2)
  return s
}

# --- steps
# take(key): cut `key: value` out of the item in S and return the value. The
# key must be whole (`text`, not the tail of `context`). A quoted value may hold
# anything. A bare one ends at a comma or brace on a one-line item, at the line
# end on a multi-line one (ML; its lines are joined with \001), and loses a
# trailing comment. A block scalar (`>` or `|`) is not followed: bad = 1.
# (No apostrophes in this program: it sits inside a single-quoted shell string.)
function cutout(   v) {
  v = substr(S, RSTART, RLENGTH); S = substr(S, 1, RSTART - 1) " " substr(S, RSTART + RLENGTH)
  sub(/^[^:]*:[ ]*/, "", v)
  return v
}
function take(key,   v) {
  if (match(S, "(^|[ {,\001])" key ":[ ]*\"([^\"\\\\]|\\\\.)*\"")) {
    v = cutout(); sub(/^"/, "", v); sub(/"$/, "", v)
    return unq(v)
  }
  if (match(S, "(^|[ {,\001])" key ":[ ]*\047([^\047]|\047\047)*\047")) {
    v = cutout(); sub(/^\047/, "", v); sub(/\047$/, "", v); gsub(/\047\047/, "\047", v)
    return v
  }
  if (match(S, "(^|[ {,\001])" key ":[ ]*" (ML ? "[^\001]*" : "[^,}]*"))) {
    v = cutout(); sub(/[ ]+#.*$/, "", v); gsub(/ +$/, "", v)
    if (v ~ /^[>|][+-]?[0-9]*$/) bad = 1
    return v
  }
  return ""
}
function step_close(   t, st, g, ev, w, isdone) {
  if (buf == "") return
  S = buf; buf = ""
  ML = (index(S, "\001") > 0)
  t = S
  gsub(/:[ ]*\047([^\047]|\047\047)*\047/, ": ", t)
  gsub(/"([^"\\]|\\.)*"/, "", t)
  if (t ~ /"/ || t ~ /:[ ]*[>|][+-]?[0-9]*[ ]*(\001|$)/) { bad = 1; worknext = 1; return }
  if (counting == "areas") {
    st = take("name"); ev = take("what"); w = take("open_question")
    if (mode == "facts" && !bad) print "area\t" flat(st) "\t" flat(ev) "\t" flat(w)
    return
  }
  if (counting == "claims") {
    st = take("text"); ev = take("evidence"); w = take("waits_on"); g = tolower(take("status"))
    if (g != "true" && g != "false") g = "unknown"
    if (g == "true") ctrue++; else if (g == "false") cfalse++; else cother++
    if (mode == "facts" && !bad) print "claim\t" top "\t" flat(rname) "\t" g "\t" flat(st) "\t" flat(ev) "\t" flat(w)
    return
  }
  isdone = (t ~ /(^|[ {,])done:[ ]*true([ ,}\001]|$)/)
  if (isdone) ndone++; else nopen++
  if (mode != "facts" || counting != "next_steps" || isdone) return
  if (t !~ /(^|[ {,])gate:/) { worknext = 1; return }
  st = take("step"); g = take("gate")
  if (bad) { worknext = 1; return }
  print "gated\t" top "\t" flat(rname) "\t" flat(st) "\t" flat(g)
  if (!worknext) print "ask\t" top "\t" flat(rname) "\t" flat(st) "\t" flat(g)
}
function steps_begin(line, key,   rest) {
  counting = key; worknext = 0; nopen = 0; ndone = 0; ctrue = 0; cfalse = 0; cother = 0; bad = 0; buf = ""; LI = -1
  rest = line; sub(/^[^:]*:/, "", rest); sub(/[ ]+#.*$/, "", rest); gsub(/^ +| +$/, "", rest)
  if (rest == "[]") counting_done = 1
  else if (rest != "") { bad = 1; counting_done = 1 }
  else counting_done = 0
}
function steps_feed(line) {
  if (counting_done) return
  if (LI < 0) LI = ind(line)
  if (ind(line) == LI && body(line) ~ /^-( |$)/) { step_close(); buf = line }
  else if (buf == "") bad = 1
  else buf = buf "\001" line
}
function steps_end() {
  if (counting == "") return
  if (counting == "areas") { step_close(); if (mode == "facts") print "areasok\t" (bad ? 0 : 1); counting = ""; return }
  step_close()
  if (bad) out(pad(F) counting ": unreadable")
  else if (counting == "claims") out(pad(F) "claims: " (ctrue + cfalse + cother) " (" ctrue " true, " cfalse " false, " cother " unknown)")
  else if (counting == "next_steps") out(pad(F) counting ": " nopen " open, " ndone " done")
  else out(pad(F) counting ": " (nopen + ndone))
  if (counting == "next_steps") { ropen = nopen; rdone = ndone; rbad = bad }
  if (counting == "claims") rcbad = bad
  counting = ""
}

# --- gotchas, first line of each
function gotcha_close() {
  if (ghead != "") {
    gl[++gn] = "  - " clip(ghead, 100)
    if (mode == "facts") print "gotcha\t" gline "\t" flat(clip(ghead, 100)) "\t" gend "\t" relearned(gtext)
  }
  ghead = ""; gwant = 0; gtext = ""
}
function relearned(s,   dates, d) {
  dates = ""
  while (match(s, /\(re-learned [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]\)/)) {
    d = substr(s, RSTART + 12, 10); dates = dates (dates == "" ? "" : ",") d
    s = substr(s, RSTART + RLENGTH)
  }
  return dates
}
function gotchas_end(   i) {
  if (top != "gotchas" || ginline) return
  gotcha_close()
  out("gotchas:  # " gn " entries, the first 100 bytes of each. Full text: continuity-state gotchas")
  for (i = 1; i <= gn; i++) out(gl[i])
  if (mode == "facts") print "gotchalines\t" gbody
}

function row_end() {
  steps_end()
  if (inrow && mode == "facts")
    print "row\t" top "\t" flat(rname) "\t" flat(rstatus) "\t" flat(rkind) "\t" flat(rserves) "\t" ropen "\t" rdone "\t" (rbad ? 0 : 1) "\t" hasns "\t" hassteps "\t" (rcbad ? 0 : 1)
  if (inrow && mode == "facts")
    print "rowx\t" top "\t" flat(rname) "\t" flat(rarea) "\t" flat(rsize) "\t" flat(rasp) "\t" flat(rinf) "\t" flat(rowner)
  inrow = 0
}
function top_end() { row_end(); gotchas_end() }
function block_flush() { if (bname != "") print btop "\t" flat(bname) "\t" flat(btext); bname = "" }
function prs(line,   s, n) {
  s = line
  while (match(s, /PRs? #[0-9]+/)) {
    n = substr(s, RSTART, RLENGTH); sub(/^PRs? #/, "", n)
    if (!((top, rname, n) in seenpr)) { seenpr[top, rname, n] = 1; print "pr\t" top "\t" flat(rname) "\t" n }
    s = substr(s, RSTART + RLENGTH)
  }
}

BEGIN { top = ""; R = -1; F = -1; found = 0; walk = (mode == "summary" || mode == "facts") }

{ sub(/\r$/, ""); blank = ($0 ~ /^[ ]*(#.*)?$/) }

# top-level key
!blank && /^[^ #-]/ {
  if (walk) top_end()
  top = keyof($0); rows = (top == "features" || top == "workflows"); R = -1; inrow = 0; taking = 0
  if (walk) {
    if (top == "gotchas") {
      gn = 0; ghead = ""; gwant = 0; G = -1; gbody = 0
      ginline = ($0 !~ /^gotchas:[ ]*(#.*)?$/)
      if (ginline) out($0)
    } else out($0)
    if (mode == "facts" && top == "areas") steps_begin($0, "areas")
  }
  if (mode == "gotchas" && top == "gotchas") print
  if (mode == "blocks") block_flush()
  next
}

mode == "gotchas" { if (top == "gotchas") print; next }

mode == "names" || mode == "row" || mode == "blocks" {
  if (!rows) next
  if (!blank && R < 0) R = ind($0)
  if (mode == "blocks") {
    if (!blank && ind($0) == R && body($0) !~ /^-/) { block_flush(); btop = top; bname = keyof($0); btext = $0 }
    else if (bname != "") btext = btext "\001" $0
    next
  }
  if (!blank && ind($0) == R && body($0) !~ /^-/) {
    taking = 0
    if (mode == "names") print keyof($0)
    else if (keyof($0) == want && !found) { found = 1; taking = 1 }
  }
  if (taking) print
  next
}

# summary and facts from here
top == "gotchas" {
  if (ginline) { out($0); next }
  if (blank) next
  gbody++
  if (G < 0) G = ind($0)
  if (ind($0) == G && body($0) ~ /^-( |$)/) {
    gotcha_close()
    gline = NR; gend = NR; gtext = $0
    ghead = body($0); sub(/^-[ ]*/, "", ghead)
    if (ghead ~ /^[>|][+-]?[0-9]*$/ || ghead == "") { ghead = ""; gwant = 1 }
    else if (ghead ~ /^"/) ghead = val("x: " ghead)
  } else {
    gend = NR; gtext = gtext " " $0
    if (gwant) { ghead = body($0); gwant = 0 }
  }
  next
}

top == "settings" && mode == "facts" && keyof($0) == "last_review" { print "lastreview\t" val($0) }
top == "settings" && mode == "facts" && keyof($0) == "product_doc" { print "productdoc\t" val($0) }
top == "settings" && mode == "facts" && keyof($0) == "review_url" { print "reviewurl\t" val($0) }

top == "areas" && mode == "facts" { if (!blank) steps_feed($0); next }

!rows { out($0); next }

blank { next }

{
  if (R < 0) R = ind($0)
  if (ind($0) == R && body($0) !~ /^-/) {            # a row starts
    row_end(); inrow = 1; F = -1; skipping = 0
    rname = keyof($0); rstatus = ""; rkind = ""; rserves = ""; ropen = 0; rdone = 0; rbad = 0; rcbad = 0; hasns = 0; hassteps = 0; rarea = ""; rsize = ""; rasp = ""; rinf = ""; rowner = ""
    out(clip($0, cut))
    next
  }
  if (!inrow) next
  if (mode == "facts") prs($0)
  if (F < 0) F = ind($0)
  if (ind($0) == F && body($0) !~ /^-/) {            # a field of the row
    steps_end(); skipping = 0
    k = keyof($0)
    if (k == "status") rstatus = val($0)
    else if (k == "kind") rkind = val($0)
    else if (k == "serves") rserves = val($0)
    else if (k == "area") rarea = val($0)
    else if (k == "owner") rowner = val($0)
    else if (k == "asked" && mode == "facts") {
      S = $0; ML = 0; asid = take("session"); aco = take("checkout")
      print "asked\t" top "\t" flat(rname) "\t" flat(asid) "\t" flat(aco) "\t" flat(take("saved"))
    }
    else if (k == "size") rsize = val($0)
    else if (k == "aspiration") { rasp = val($0); if (rasp ~ /^[>|][+-]?[0-9]*$/) rasp = "" }
    else if (k == "inferred") { rinf = val($0); gsub(/^\[|\]$|[ ]/, "", rinf) }
    if ((k == "summary" || k == "artifacts") && top != "workflows") skipping = 1
    else if (k == "next_steps" || k == "steps" || k == "claims") { steps_begin($0, k); if (k == "steps") hassteps = 1; else if (k == "next_steps") hasns = 1 }
    else out(clip($0, cut))
    next
  }
  if (skipping) next
  if (counting != "") { steps_feed($0); next }
  out(clip($0, cut))                                 # nested under a kept field
}

END {
  if (walk) top_end()
  if (mode == "blocks") block_flush()
  if (mode == "row") exit(found ? 0 : 1)
}
'

cb_summary() { LC_ALL=C awk -v mode=summary -v cut="${1:-200}" "$CB_AWK"; }
cb_row()     { LC_ALL=C awk -v mode=row -v want="$1" "$CB_AWK"; }
cb_names()   { LC_ALL=C awk -v mode=names "$CB_AWK"; }
cb_gotchas() { LC_ALL=C awk -v mode=gotchas "$CB_AWK"; }
cb_facts()   { LC_ALL=C awk -v mode=facts "$CB_AWK"; }
cb_blocks()  { LC_ALL=C awk -v mode=blocks "$CB_AWK"; }
# cb_row_head <name>: the row's lines before its first list field (next_steps,
# steps, claims, in_progress, artifacts): its name, status, summary and next,
# for reading what the row is about without its steps.
cb_row_head() { cb_row "$1" | LC_ALL=C awk 'NR == 1 { print; next } { match($0, /^ */); i = RLENGTH } F == "" && $0 !~ /^[ ]*$/ { F = i } i == F && $0 ~ /^ *(next_steps|steps|claims|in_progress|artifacts):/ { exit } { print }'; }

# --- writers: each reads the board on stdin and prints the edited board.
# Values are YAML scalars the caller has already quoted (a JSON string is a
# valid double-quoted YAML scalar). Lines this does not touch pass through
# byte for byte.
#
#   cb_set_setting <key> <value>       set settings.<key>, creating settings: if absent;
#                                      a flow-style `settings: { … }` is rewritten as a
#                                      block. Exit 2, nothing usable printed, when the
#                                      flow holds what this can't follow (a nested map)
#   cb_set_field <row> <key> <value>   set a field on a features/workflows row; an
#                                      empty value removes the field
#   cb_set_areas <file>                replace the top-level areas: block with the
#                                      file (a whole block, `areas:` line included),
#                                      wherever it sits; insert it before features:
#                                      when there is none
#   cb_add_row <section> <file>        append a row to features: or workflows:; the
#                                      file holds `name:` then its fields, unindented
CB_W_AWK='
function ind(s) { match(s, /^ */); return RLENGTH }
function keyof(s) { sub(/^ +/, "", s); sub(/:.*/, "", s); return s }
function pad(n,   s) { s = ""; while (n-- > 0) s = s " "; return s }
# Blank and comment lines after a row being edited wait in HELD until the next
# content line says whether the row went on (print them) or ended (the new
# field goes first, so it stays inside the row and above a comment heading the next row).
function flush_held() { printf "%s", HELD; HELD = "" }
function emit_file(prefix_header, prefix_body,   line, first) {
  first = 1
  while ((getline line < file) > 0) {
    if (op == "areas") print line
    else { print (first ? prefix_header : prefix_body) line; first = 0 }
  }
  close(file)
}
# flow_items(s): read a one-line flow map ("{ a: 1, b: \"x, y\" }", a trailing
# comment allowed) into FK[i] / FV[i]; returns the count, -1 when it holds what
# this does not follow (nesting, an unclosed quote, text after the brace).
function flow_items(s,   i, c, q, cur, n, rest) {
  sub(/^[ ]*/, "", s)
  if (substr(s, 1, 1) != "{") return -1
  n = 0; q = ""; cur = ""
  for (i = 2; i <= length(s); i++) {
    c = substr(s, i, 1)
    if (q != "") { cur = cur c; if (c == q && !(q == "\"" && substr(s, i - 1, 1) == "\\")) q = ""; continue }
    if (c == "\"" || c == "\047") { q = c; cur = cur c; continue }
    if (c == "{" || c == "[") return -1
    if (c == "," || c == "}") {
      if (cur ~ /[^ ]/ && !flow_kv(cur, ++n)) return -1
      cur = ""
      if (c == "}") { rest = substr(s, i + 1); sub(/^[ ]*(#.*)?$/, "", rest); return (rest == "" ? n : -1) }
      continue
    }
    cur = cur c
  }
  return -1
}
function flow_kv(item, n) {
  gsub(/^ +| +$/, "", item)
  if (!match(item, /^[A-Za-z0-9_.-]+[ ]*:/)) return 0
  FK[n] = substr(item, 1, RLENGTH); sub(/[ ]*:$/, "", FK[n])
  FV[n] = substr(item, RLENGTH + 1); sub(/^ +/, "", FV[n])
  return 1
}
BEGIN { top = ""; done = 0; R = -1; inrow = 0; F = -1; skipping = 0; cont = 0; value = ENVIRON["CB_VALUE"] }
{ sub(/\r$/, ""); blank = ($0 ~ /^[ ]*(#.*)?$/) }
!blank && /^[^ #-]/ {
  # leaving a block: finish what was pending there
  if (op == "setting" && top == "settings" && !done) { print "  " key ": " value; done = 1 }
  if (op == "field" && inrow && !done) { if (value != "") print pad(F < 0 ? R + 2 : F) key ": " value; done = 1 }
  flush_held()
  if (op == "addrow" && top == section && !done) { emit_file(pad(R < 0 ? 2 : R), pad(R < 0 ? 4 : R + 2)); done = 1 }
  inrow = 0; skipping = 0
  top = keyof($0); R = -1
  if (op == "areas" && top == "areas" && !done) { emit_file(); print ""; done = 1; skipping = 1; next }
  if (op == "areas" && top == "features" && !done && !has_areas) { emit_file(); print ""; done = 1 }
  if (op == "setting" && top == "settings" && !done && $0 !~ /^settings:[ ]*(#.*)?$/) {   # flow style: rewrite as a block
    fv = $0; sub(/^settings:/, "", fv); n = flow_items(fv)
    if (n < 0) { print "cb_set_setting: settings: is in a form this can not edit; write it as a block, one key per line" > "/dev/stderr"; failed = 1; exit 2 }
    print "settings:"
    for (i = 1; i <= n; i++) if (FK[i] == key) { print "  " key ": " value; done = 1 } else print "  " FK[i] ": " FV[i]
    if (!done) print "  " key ": " value
    done = 1; seen_settings = 1; next
  }
  if (op == "setting" && top != "settings" && !done && !seen_settings && !has_settings) { print "settings:"; print "  " key ": " value; print ""; done = 1 }
  if (top == "settings") seen_settings = 1
  print; next
}
skipping && op == "areas" && top == "areas" { next }
op == "setting" && top == "settings" && !blank && ind($0) == 2 && keyof($0) == key && !done { print "  " key ": " value; done = 1; next }
op == "field" && inrow && !done && blank && (top == "features" || top == "workflows") { HELD = HELD $0 "\n"; next }
op == "field" && (top == "features" || top == "workflows") && !blank {
  if (cont && (ind($0) > CF || (ind($0) == CF && $0 ~ /^ *-/))) next   # the replaced field went on: deeper lines, or a block list at its own indent
  cont = 0
  if (R < 0) R = ind($0)
  if (ind($0) == R && $0 !~ /^ *-/) {
    if (inrow && !done) { if (value != "") print pad(F < 0 ? R + 2 : F) key ": " value; done = 1 }
    flush_held()
    inrow = (keyof($0) == row && !done); F = -1; print; next
  }
  flush_held()
  if (inrow) {
    if (F < 0) F = ind($0)
    if (ind($0) == F && $0 !~ /^ *-/ && keyof($0) == key) { if (value != "") print pad(F) key ": " value; done = 1; inrow = 0; cont = 1; CF = F; next }
  }
}
op == "addrow" && top == section && !blank && R < 0 { R = ind($0) }
{ print }
END {
  if (failed) exit 2
  if (op == "setting" && !done) { if (top == "settings") print "  " key ": " value; else { print "settings:"; print "  " key ": " value } }
  if (op == "field" && inrow && !done && value != "") print pad(F < 0 ? R + 2 : F) key ": " value
  flush_held()
  if (op == "areas" && !done) emit_file()
  if (op == "addrow" && !done) { if (top != section) print section ":"; emit_file(pad(R < 0 ? 2 : R), pad(R < 0 ? 4 : R + 2)) }
}
'
# Values travel in the environment: awk -v would turn a quoted value's \" into a bare quote.
# The board is read twice: first for which top-level blocks exist further down.
_cb_write() {
  local t rc
  t=$(mktemp) || return 3
  cat > "$t"
  LC_ALL=C awk -v has_settings="$(grep -c '^settings:' "$t")" -v has_areas="$(grep -c '^areas:' "$t")" "$@" "$CB_W_AWK" "$t"; rc=$?
  rm -f "$t"; return $rc
}
cb_set_setting() { CB_VALUE="$2" _cb_write -v op=setting -v key="$1"; }
cb_set_field()   { CB_VALUE="$3" _cb_write -v op=field -v row="$1" -v key="$2"; }
cb_set_areas()   { _cb_write -v op=areas -v file="$1"; }
cb_add_row()     { _cb_write -v op=addrow -v section="$1" -v file="$2"; }
