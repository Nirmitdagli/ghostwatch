"""Daily snapshots on disk.

  data/snapshots/YYYY-MM-DD/<source>__<board>.json   one small record per job (no description)
  data/texts/<ab>/<sha1>.txt                         each distinct description, written once

Job descriptions rarely change, so storing them by content hash keeps the daily git commit to a
few KB per board instead of re-committing every description every day. load_history puts the
text back, so the scoring code never sees the difference. Old snapshots that still carry an
inline "text" field load as before.
"""
import hashlib
import json
import os

DEFAULT_DIR = os.path.join("data", "snapshots")


def _texts_dir(root):
    return os.path.join(os.path.dirname(os.path.abspath(root)), "texts")


def _text_path(root, digest):
    return os.path.join(_texts_dir(root), digest[:2], digest + ".txt")


def text_digest(text):
    return hashlib.sha1((text or "").encode("utf-8")).hexdigest()


def save_snapshot(day, source, board, jobs, root=DEFAULT_DIR):
    d = os.path.join(root, day)
    os.makedirs(d, exist_ok=True)
    slim = []
    for j in jobs:
        j = dict(j)
        text = j.pop("text", None) or ""
        digest = text_digest(text)
        tpath = _text_path(root, digest)
        if not os.path.exists(tpath):
            os.makedirs(os.path.dirname(tpath), exist_ok=True)
            with open(tpath, "w", encoding="utf-8") as f:
                f.write(text)
        j["text_sha1"] = digest
        slim.append(j)
    path = os.path.join(d, "%s__%s.json" % (source, board))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(slim, f, indent=1, sort_keys=True)
    return path


def _hydrate(job, root, cache):
    if "text" in job or "text_sha1" not in job:
        return job
    digest = job.pop("text_sha1")
    if digest not in cache:
        try:
            with open(_text_path(root, digest), encoding="utf-8") as f:
                cache[digest] = f.read()
        except FileNotFoundError:
            cache[digest] = ""
    job["text"] = cache[digest]
    return job


def load_history(root=DEFAULT_DIR):
    """Return {(source, board): [(day, {job_id: job}), ...]} sorted by day."""
    hist, cache = {}, {}
    if not os.path.isdir(root):
        return hist
    for day in sorted(os.listdir(root)):
        ddir = os.path.join(root, day)
        if not os.path.isdir(ddir):
            continue
        for name in sorted(os.listdir(ddir)):
            if not name.endswith(".json") or "__" not in name:
                continue
            source, board = name[:-5].split("__", 1)
            with open(os.path.join(ddir, name), encoding="utf-8") as f:
                jobs = json.load(f)
            hist.setdefault((source, board), []).append(
                (day, {j["id"]: _hydrate(j, root, cache) for j in jobs}))
    return hist


def read_boards(path="boards.txt"):
    """Lines like 'greenhouse gleanwork'. '#' starts a comment."""
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if line:
                source, board = line.split()[:2]
                out.append((source, board))
    return out


def read_board_names(path="boards.txt"):
    """{board_token: display name} from an optional third column onward."""
    names = {}
    if not os.path.exists(path):
        return names
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.split("#", 1)[0].split()
            if len(parts) >= 3:
                names[parts[1]] = " ".join(parts[2:])
    return names
