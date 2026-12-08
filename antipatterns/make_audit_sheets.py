#!/usr/bin/env python3
"""Final report (E5, E6): blind audit sheets for two people who did not write the detector.

Usage: make_audit_sheets.py SRC_DIR COUNTS_DIR OUT_DIR
  audit_blocks_blind.csv   60 catch blocks from the eight extra releases (30 flagged Dummy Handler, 30 not
                           flagged), shuffled, WITHOUT the detector's answer. Reviewer fills 'is_dummy_handler'.
  audit_blocks_key.csv     the detector's answer (do not open before the review).
  audit_links_blind.csv    30 fix commits (message-linked bug fixes from the extra releases) to be judged
                           'real bug fix? yes/no' from the commit page.
Fixed random seed, so re-running gives the same sample.
"""
import subprocess
import sys

import numpy as np
import pandas as pd

URL = {"Lang": "apache/commons-lang", "Codec": "apache/commons-codec", "Compress": "apache/commons-compress", "Gson": "google/gson"}


def main(src, counts, out):
    rng = np.random.default_rng(5570)
    rel = pd.read_csv(f"{counts}/extra_releases/releases.csv").set_index("name")
    b = pd.read_csv(f"{out}/multi_blocks.csv")
    b = b[b.release.isin(rel[rel.list_source == "extra"].index)].copy()
    b["flag"] = b.dummy_handler
    pick = pd.concat([b[b.flag == 1].sample(30, random_state=5570), b[b.flag == 0].sample(30, random_state=5570)])
    pick = pick.sample(frac=1, random_state=1).reset_index(drop=True)
    pick.insert(0, "id", [f"B{i+1:02d}" for i in range(len(pick))])
    pick["link"] = [f"https://github.com/{URL[r.library]}/blob/{rel.loc[r.release,'tag']}/{r.file}#L{r.line}" for r in pick.itertuples()]
    blind = pick[["id", "release", "library", "file", "line", "link", "snippet"]].copy()
    for c in ["is_dummy_handler (yes/no)", "reviewer_initials", "notes"]:
        blind[c] = ""
    blind.to_csv(f"{out}/audit_blocks_blind.csv", index=False)
    pick[["id", "flag", "dummy_empty", "dummy_logonly", "swallow_kind"]].to_csv(f"{out}/audit_blocks_key.csv", index=False)

    rows = []
    for name, r in rel[rel.list_source == "extra"].iterrows():
        keys = [l.strip() for l in open(f"{counts}/extra_releases/{name}/bug_keys.txt")] if name.startswith(("lang", "codec", "compress")) else []
        if not keys:
            continue
        repo = f"{src}/{r.folder}"
        pat = "(" + "|".join(keys) + ")([^0-9]|$)"
        log = subprocess.run(["git", "-C", repo, "log", "origin/HEAD" if False else "--all", f"--since={r.release_date}",
                              f"--until={r.window_end}", "--no-merges", "-E", f"--grep={pat}", "--pretty=%H|%cs|%s"],
                             capture_output=True, text=True).stdout.splitlines()
        for l in log:
            h, d, s = l.split("|", 2)
            rows.append({"release": name, "library": r.library, "commit": h, "date": d, "subject": s[:160],
                         "link": f"https://github.com/{URL[r.library]}/commit/{h}"})
    links = pd.DataFrame(rows).drop_duplicates("commit")
    k = min(30, len(links))
    links = links.sample(k, random_state=5570).reset_index(drop=True)
    links.insert(0, "id", [f"L{i+1:02d}" for i in range(k)])
    for c in ["real_bug_fix (yes/no)", "reviewer_initials", "notes"]:
        links[c] = ""
    links.to_csv(f"{out}/audit_links_blind.csv", index=False)
    print(f"{len(blind)} blocks, {len(links)} links")


if __name__ == "__main__":
    main(*sys.argv[1:4])
