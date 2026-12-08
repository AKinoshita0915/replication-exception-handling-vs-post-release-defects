#!/usr/bin/env python3
"""Final report (E3, E4): run the detector on all 12 releases (4 original + 8 extra, 3 per library).

Usage: multi_release.py SRC_DIR COUNTS_DIR OUT_DIR
  SRC_DIR     folder with git clones commons-lang, commons-codec, commons-compress, gson
              (full or blobless clones; each release tag is checked out in turn)
  COUNTS_DIR  the 'counts' folder (releases.csv and the file lists in extra_releases/)
  OUT_DIR     writes multi_files.csv and multi_blocks.csv

Per catch block it records the four anti-patterns, whether a Dummy Handler is empty or log-only,
and whether the handler only returns a value or only continues/breaks ("swallow-like"; E3).
Per file it records size (lines of code) and whether a post-release fix changed the file.
"""
import csv
import os
import subprocess
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from detect import PARSER, analyse_clause, descendants, read_list, statements, text  # noqa: E402

ORIG_PREFIX = {"Lang": "lang", "Codec": "codec", "Compress": "compress", "Gson": "gson"}
PATS = ["generic_catch", "dummy_handler", "log_and_throw", "ignoring_interrupted"]


def lists_for(row, counts):
    if row.list_source == "original":
        p = ORIG_PREFIX[row.library]
        return (read_list(f"{counts}/{p}_catch_files.txt"), set(read_list(f"{counts}/{p}_fixed_files.txt")),
                set(read_list(f"{counts}/{p}_fixed_files_nolimit.txt")))
    d = f"{counts}/extra_releases/{row.name}"
    return (read_list(f"{d}/catch_files.txt"), set(read_list(f"{d}/fixed_files.txt")),
            set(read_list(f"{d}/fixed_files_nolimit.txt")))


def swallow_kind(stmts):
    """Handler that is not a Dummy Handler but only returns, or only continues/breaks."""
    kinds = [s.type for s in stmts]
    if kinds and all(k in ("continue_statement", "break_statement") for k in kinds):
        return "continue_break"
    if len(kinds) == 1 and kinds[0] == "return_statement":
        return "return_only"
    return ""


def main(src, counts, out):
    os.makedirs(out, exist_ok=True)
    rel = pd.read_csv(f"{counts}/extra_releases/releases.csv")
    blocks, files = [], []
    for r in rel.itertuples():
        repo = f"{src}/{r.folder}"
        subprocess.run(["git", "-C", repo, "checkout", "-q", "--force", r.tag], check=True)
        sha = subprocess.run(["git", "-C", repo, "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
        catch_files, fixed, fixed_nl = lists_for(r, counts)
        for rp in catch_files:
            data = open(f"{repo}/{rp}", "rb").read()
            tree = PARSER.parse(data)
            ff = {p: 0 for p in PATS + ["dummy_empty", "dummy_logonly", "swallow_like"]}
            n = 0
            for node in descendants(tree.root_node):
                if node.type != "catch_clause":
                    continue
                n += 1
                types, n_stmt, flags, body = analyse_clause(node)
                dummy_empty = int(flags["dummy_handler"] and n_stmt == 0)
                dummy_log = int(flags["dummy_handler"] and n_stmt > 0)
                sk = "" if flags["dummy_handler"] else swallow_kind(statements(body) if body is not None else [])
                for p in PATS:
                    ff[p] += int(flags[p])
                ff["dummy_empty"] += dummy_empty
                ff["dummy_logonly"] += dummy_log
                ff["swallow_like"] += int(bool(sk))
                blocks.append({"release": r.name, "library": r.library, "file": rp, "line": node.start_point[0] + 1,
                               "types": "|".join(types), "statements": n_stmt,
                               **{p: int(flags[p]) for p in PATS}, "dummy_empty": dummy_empty,
                               "dummy_logonly": dummy_log, "swallow_kind": sk,
                               "snippet": " ".join(text(node).split())[:200]})
            files.append({"release": r.name, "library": r.library, "tag": r.tag, "commit": sha, "file": rp,
                          "loc": data.count(b"\n") + 1, "catch_blocks": n, "defective": int(rp in fixed),
                          "defective_no_window_end": int(rp in fixed_nl), "parse_errors": int(tree.root_node.has_error), **ff})
        print(f"{r.name}: {len(catch_files)} listed catch files", flush=True)
    for name, rows in (("multi_files.csv", files), ("multi_blocks.csv", blocks)):
        with open(f"{out}/{name}", "w", newline="", encoding="utf8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    print(f"{len(files)} file-releases, {len(blocks)} blocks -> {out}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
