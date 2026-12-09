# -*- coding: utf-8 -*-
import hashlib
import json
import os
import re
import sys

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENDOR = os.path.join(KIT, "vendor")
CONFIG = os.path.join(KIT, "config")
if VENDOR not in sys.path:
    sys.path.insert(0, VENDOR)

TEXT_EXT = (".py", ".json", ".txt", ".md", ".csv", ".cfg")


def sha256_file(path, normalise_text=None):
    if normalise_text is None:
        normalise_text = path.endswith(TEXT_EXT) and os.path.getsize(path) < 50_000_000
    h = hashlib.sha256()
    if normalise_text:
        with open(path, "rb") as f:
            h.update(f.read().replace(b"\r\n", b"\n"))
        return h.hexdigest()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def md5_file(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def dump_json(obj, path):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=1, sort_keys=True, default=str)
    os.replace(tmp, path)


def study():
    return load_json(os.path.join(CONFIG, "study_O1.json"))


def prereg_ok():
    pre = os.path.join(KIT, "PREREG_O1.txt")
    lock = os.path.join(KIT, "PREREG_O1.sha256")
    want = open(lock, encoding="utf-8").read().split()[0]
    got = sha256_file(pre, True)
    return got == want, got, want


def kit_manifest_check():
    man = os.path.join(KIT, "KIT_SHA256SUMS.txt")
    bad = []
    for line in open(man, encoding="utf-8"):
        m = re.match(r"([0-9a-f]{64})  (.+)$", line.strip())
        if not m:
            continue
        p = os.path.join(KIT, m.group(2))
        if not os.path.exists(p):
            bad.append((m.group(2), "MISSING"))
        elif sha256_file(p, True) != m.group(1):
            bad.append((m.group(2), "HASH MISMATCH"))
    return bad


def lock():
    return load_json(os.path.join(VENDOR, "exclusions_P0_1.json"))


def locked_nodes(name):
    return {n["id"]: n for n in lock()[name]["nodes"] if n["eligible"]}


def cell_id(dataset, node, delay):
    return f"{dataset}__{node}__d{int(delay):03d}"
