#!/usr/bin/env python3
"""Folds new Nitro Drifter scores into data/leaderboard.json.

The game posts every run that makes the world top ten to a public relay topic (ntfy.sh). This script reads what the
relay still holds (it keeps messages for ~12 hours), checks each one and merges the valid ones into the board.
Run by .github/workflows/leaderboard.yml every few minutes; the workflow commits the file when it changed.
"""
import hashlib, json, os, re, sys, urllib.request
from datetime import datetime, timezone

TOPIC = os.environ.get("LB_TOPIC", "nitro-drifter-1ab46f9711fcb22ab742")
SALT = os.environ.get("LB_SALT", "")
BOARD = "data/leaderboard.json"
KEEP = 50                      # entries kept in the file (the game shows the top 10)
MAX_SCORE = 5_000_000
MAX_DIST = 500_000
BLOCK = ["FUCK", "SHIT", "CUNT", "NIGG", "FAGG", "BITCH", "DICK", "PUSSY", "WHORE", "SLUT", "RAPE", "NAZI", "HITLER", "COCK"]


def messages():
    src = os.environ.get("NTFY_FILE")          # test hook: a file of ntfy JSON lines
    if src:
        lines = open(src).read().splitlines()
    else:
        req = urllib.request.Request("https://ntfy.sh/%s/json?poll=1&since=all" % TOPIC,
                                     headers={"User-Agent": "nitro-drifter-leaderboard"})
        with urllib.request.urlopen(req, timeout=30) as r:
            lines = r.read().decode().splitlines()
    for line in lines:
        try:
            j = json.loads(line)
        except ValueError:
            continue
        if j.get("event") == "message":
            yield j


def clean_name(raw):
    name = "".join(c for c in str(raw).upper() if c.isalnum() and c.isascii() or c in " -_.!")[:12].strip()
    flat = name.translate(str.maketrans("013457@$", "OIEASTAS")).replace(" ", "").replace("-", "").replace("_", "").replace(".", "")
    if not name or any(b in flat for b in BLOCK):
        return "PLAYER"
    return name


def valid(msg):
    try:
        d = json.loads(msg["message"])
        uid, name = str(d["uid"]), str(d["name"])
        score, dist, combo = int(d["score"]), int(d["dist"]), int(d["combo"])
    except (ValueError, KeyError, TypeError):
        return None
    if d.get("v") != 1 or d.get("game") != "ride" or not re.fullmatch(r"[0-9a-f]{16}", uid):
        return None
    if not (1 <= score <= MAX_SCORE and 0 <= dist <= MAX_DIST and 0 <= combo <= 100000):
        return None
    want = hashlib.sha256(("%s|%s|%d|%d|%s" % (uid, name, score, dist, SALT)).encode()).hexdigest()[:16]
    if d.get("sig") != want:
        return None
    day = datetime.fromtimestamp(int(msg.get("time", 0)), timezone.utc).strftime("%Y-%m-%d")
    return {"name": clean_name(name), "score": score, "distance": dist, "combo": combo, "date": day, "uid": uid}


def main():
    if not SALT:
        sys.exit("LB_SALT is not set")
    try:
        board = json.load(open(BOARD))
    except (OSError, ValueError):
        board = {}
    scores = [e for e in board.get("scores", []) if isinstance(e, dict)]
    seen = {e.get("uid") for e in scores}
    added = 0
    for msg in messages():
        e = valid(msg)
        if e and e["uid"] not in seen:
            seen.add(e["uid"])
            scores.append(e)
            added += 1
    if not added:
        print("no new scores")
        return
    scores.sort(key=lambda e: (-int(e["score"]), e["date"]))
    out = {"game": "Nitro Drifter", "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "scores": scores[:KEEP]}
    with open(BOARD, "w") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    print("added", added, "score(s)")


main()
