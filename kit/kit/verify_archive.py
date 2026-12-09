# -*- coding: utf-8 -*-
"""Usage: python -I kit/verify_archive.py <results_*.tar.gz> <empty_extract_dir>
Checks the archive sha256 against <archive>.sha256 (if present), extracts it, re-hashes every file listed in SHA256SUMS and
reports unlisted or mismatching files. Exit 0 iff everything matches."""
import hashlib
import os
import sys
import tarfile


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 22), b""):
            h.update(c)
    return h.hexdigest()


def main(arc, dest):
    ok = True
    side = arc + ".sha256"
    if os.path.exists(side):
        want = open(side, encoding="utf-8").read().split()[0]
        got = sha(arc)
        print(f"{'PASS' if got == want else 'FAIL'} archive sha256 {got}")
        ok &= got == want
    with tarfile.open(arc, "r:gz") as tar:
        tar.extractall(dest, filter="data")
    roots = [d for d in os.listdir(dest) if os.path.isdir(os.path.join(dest, d))]
    root = os.path.join(dest, roots[0])
    listed = {}
    for line in open(os.path.join(root, "SHA256SUMS"), "rb").read().decode("utf-8").split("\n"):
        if line.strip():
            h, rel = line.split("  ", 1)
            listed[rel] = h
    bad = [rel for rel, h in listed.items() if not os.path.exists(os.path.join(root, rel)) or sha(os.path.join(root, rel)) != h]
    present = {os.path.relpath(os.path.join(dp, f), root).replace(os.sep, "/") for dp, _, fn in os.walk(root) for f in fn}
    extra = sorted(present - set(listed) - {"SHA256SUMS"})
    print(f"listed {len(listed)}, mismatching/missing {len(bad)}, unlisted {len(extra)}")
    for r in bad[:20]:
        print("  BAD", r)
    for r in extra[:20]:
        print("  UNLISTED", r)
    ok &= not bad and not extra
    print("ARCHIVE OK" if ok else "ARCHIVE NOT OK")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
