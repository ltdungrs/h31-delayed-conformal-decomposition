# -*- coding: utf-8 -*-
"""Usage: python -I kit/fetch_data.py <data_dir> [--verify-only]
Downloads every file of config/data_manifest.json into <data_dir> (resumable, HTTP Range), then verifies bytes, sha256 and
the publisher md5. Writes <data_dir>/fetch_report.json. Exit 0 only if every file verifies.
Never crashes on a network/TLS error: a file that cannot be downloaded is reported with a manual-download instruction
(browser or curl, then --verify-only). Known case: archive.ics.uci.edu fails certificate verification on Python 3.11.9 /
OpenSSL 3.0.13 ("certificate has expired") while curl and browsers succeed (investor review 2026-11-29, B3)."""
import http.client
import os
import ssl
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C

UA = {"User-Agent": "research-data-client"}


def download(url, dest, size):
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    part = dest + ".part"
    for attempt in range(1, 21):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        if have >= size:
            break
        req = urllib.request.Request(url, headers=dict(UA, Range=f"bytes={have}-"))
        try:
            with urllib.request.urlopen(req, timeout=120) as r, open(part, "ab" if r.status == 206 else "wb") as f:
                t0, got = time.time(), 0
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
                    got += len(b)
                    if got % (200 << 20) < (1 << 20):
                        print(f"  {os.path.basename(dest)} {(have + got) / size:6.1%} {got / max(time.time() - t0, 1e-3) / 1e6:5.1f} MB/s", flush=True)
        except urllib.error.URLError as e:
            if isinstance(getattr(e, "reason", None), ssl.SSLError):
                raise
            print(f"  attempt {attempt} interrupted: {e}; retry in 30 s", flush=True)
            time.sleep(30)
        except (TimeoutError, ConnectionError, http.client.HTTPException) as e:
            print(f"  attempt {attempt} interrupted: {e!r}; retry in 30 s", flush=True)
            time.sleep(30)
    got = os.path.getsize(part) if os.path.exists(part) else 0
    if got != size:
        raise IOError(f"size {got} != {size} after retries")
    os.replace(part, dest)


def manual_hint(f, dest, err):
    print(f"  DOWNLOAD FAILED: {err!r}", flush=True)
    print("  Manual download (then re-run with --verify-only):", flush=True)
    print(f"    browser: open {f['url']} and save the file as {dest}", flush=True)
    print(f"    curl   : curl.exe -L -o \"{dest}\" \"{f['url']}\"   (Windows: type curl.exe, not curl; Linux: curl)", flush=True)
    print(f"    a browser saves it to Downloads as {f['url'].rsplit('/', 1)[-1]}: rename it to {os.path.basename(dest)} and move it "
          f"to {os.path.dirname(dest) or '.'}", flush=True)


def main(data_dir, verify_only=False):
    man = C.load_json(os.path.join(C.CONFIG, "data_manifest.json"))
    rep, ok_all = [], True
    for f in man["files"]:
        dest = os.path.join(data_dir, f["path"])
        err = None
        if not verify_only and not (os.path.exists(dest) and os.path.getsize(dest) == f["bytes"]):
            print(f"download {f['path']} ({f['bytes'] / 1e6:.1f} MB)", flush=True)
            try:
                download(f["url"], dest, f["bytes"])
            except Exception as e:
                err = repr(e)
                manual_hint(f, dest, e)
        row = {"path": f["path"], "exists": os.path.exists(dest), "download_error": err}
        if row["exists"]:
            row["bytes"] = os.path.getsize(dest)
            row["sha256"] = C.sha256_file(dest, False)
            row["sha256_ok"] = row["sha256"] == f["sha256"]
            if f["md5_publisher"]:
                row["md5"] = C.md5_file(dest)
                row["md5_ok"] = row["md5"] == f["md5_publisher"]
        ok = row["exists"] and row.get("sha256_ok", False) and row.get("md5_ok", True) and row["bytes"] == f["bytes"]
        row["PASS"] = bool(ok)
        ok_all &= ok
        print(f"{'PASS' if ok else 'FAIL'}  {f['path']}  sha256={row.get('sha256')}", flush=True)
        rep.append(row)
    C.dump_json({"files": rep, "all_pass": bool(ok_all)}, os.path.join(data_dir, "fetch_report.json"))
    print("ALL PASS" if ok_all else "SOME FILES FAILED - see the manual-download lines above and fetch_report.json")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], "--verify-only" in sys.argv))
