# continuity-map.jq — assembles continuity-map's snapshot (see that script for
# the output shape). Inputs: $now, $weeks, $root, $projects (path TAB has-board
# lines), $wt (wt:status --all --tsv), $sessions (mtime TAB ./dir/... lines),
# $audits[0] {project: audit JSON}, $hist[0] {project: [commit epochs]}.

def encode: gsub("[^A-Za-z0-9-]"; "-");
def fold:
  if . == null then "other"
  elif IN("building", "polishing", "in-progress", "hardening", "exploring") then "active"
  elif IN("planned", "backlog", "idea", "ready") then "planned"
  elif . == "parked" then "parked"
  elif IN("shipped", "done", "superseded", "moved") then "done"
  else "other" end;
def bins(ts): (ts | map((($now - .) / 604800) | floor) | map(select(. >= 0 and . < $weeks))) as $w
  | [range(0; $weeks) as $i | ($w | map(select(. == $i)) | length)];
def day: if . == null then null else strftime("%Y-%m-%d") end;
# the audit's guess: a worktree named after the row, or <row>-N
def guesses($row): . == $row or (startswith($row + "-") and (ltrimstr($row + "-") | test("^[0-9]+$")));
def lines: split("\n") | map(select(. != ""));

900 as $live_s
| ($projects | lines | map(split("\t") | {path: .[0], board: (.[1] == "1"), name: (.[0] | split("/") | last)})) as $plist
| ($plist | map({key: (.path | encode), value: .name}) | from_entries) as $byenc
| ($byenc | keys | sort_by(-length)) as $encs
| ($wt | lines | .[1:] | map(split("\t") | {repo: .[0], name: .[2], verdict: .[3], state: .[4], activity: .[9]})) as $wts
| ($sessions | lines | map(split("\t") | {t: (.[0] | tonumber), dir: (.[1] | ltrimstr("./") | split("/")[0])})
   # the project whose encoded path is the longest prefix (whole, or followed by "-":
   # a worktree, or a session started in a subfolder)
   | map(. as $s
     | (first($encs[] as $e | select($s.dir == $e or ($s.dir | startswith($e + "-"))) | $e)) as $k
     | select($k != null)
     | ($s.dir[($k | length):]) as $rest
     | $s + {project: $byenc[$k], wt: (if ($rest | startswith("--claude-worktrees-")) then $rest[19:] else null end)})) as $sess
| {
    generated: ($now | todate),
    now: $now,
    weeks: [range(0; $weeks) as $i | ($now - ($i + 1) * 604800 + 1) | day],
    live_minutes: ($live_s / 60),
    projects: [
      $plist[] as $p
      | ($sess | map(select(.project == $p.name))) as $ps
      | ($wts | map(select(.repo == $p.path))) as $pw
      | ($audits[0][$p.name]) as $a
      | select($p.board or ($ps | length) > 0 or ($pw | length) > 0)
      | (($a.rows // []) | map(select(.section == "features"))) as $rows
      # a worktree's row: the audit's match for a worktree that exists (owner or name), else the name guess
      | (($a.sessions.items // []) | map(select(.row != null) | {key: .name, value: .row}) | from_entries) as $owned
      | ($ps | map(select(.wt != null)) | map(.wt as $w | . + {row: ($owned[$w] // ([$rows[] | .name as $n | select($w | guesses($n)) | $n] | first))})) as $wsess
      | {
          name: $p.name,
          path: $p.path,
          board: ($p.board and $a != null),
          review_url: ($a.review_url // null),
          areas: [($a.areas // [])[] | {name, what}],
          weekly: {board: bins($hist[0][$p.name] // []), sessions: bins($ps | map(.t))},
          last_activity: ([($ps | map(.t) | max), (($hist[0][$p.name] // []) | max)] | map(select(. != null)) | max | day),
          rows: [
            $rows[] as $r
            | ($a.sessions.items // [] | map(select(.row == $r.name))) as $rs
            | ($wsess | map(select(.row == $r.name))) as $rf
            | {
                name: $r.name, section: $r.section, status: $r.status, state: ($r.status | fold),
                kind: ($r.kind | if type == "string" then ascii_downcase else . end), area: $r.area, size: $r.size, open: $r.open, done: $r.done,
                live: (($rs | any(.running == true)) or ($rf | any(.t > $now - $live_s))),
                sessions: [$rs[] | {name, state, activity}],
                weekly: bins($rf | map(.t)),
                last_activity: ($rf | map(.t) | max | day)
              }
          ],
          loose: (($wsess | map(select(.row == null))) as $l
                  | {weekly: bins($l | map(.t)),
                     worktrees: ([($l | map(.wt)[]), ($pw | map(.name) | map(select(. as $n | ($owned[$n] == null) and ($rows | all(. as $r | ($n | guesses($r.name)) | not)))))[]] | unique)})
        }
      | . + {live: ((.rows | any(.live)) or ($pw | any(.state == "running" and .verdict != "orphan")) or ($ps | any(.t > $now - $live_s)))}
    ]
  }
