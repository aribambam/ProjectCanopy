"""A separate copy of the dashboard for user acceptance testing (UAT, 30 Nov 2026).

Every tester starts from the same state, and nothing a tester does reaches the real dashboard (port 8001) or its notes.

  scripts/uat.sh start        reset to a clean state and open a fresh browser window for the next tester
  scripts/uat.sh save T1      keep what tester T1 did (decisions, notes, new applicants) before the next reset
  scripts/uat.sh stop         stop the UAT copy and close its browser window
  scripts/uat.sh status       what is pinned, and whether the copy is running
  scripts/uat.sh pin          take a fresh copy of the code and data (only after a deliberate fix, between testers)
  scripts/uat.sh pin-tester T3   give one tester their own pinned copy of today's code (round 2, 4 Dec): the
                               others keep theirs and their links keep working. Then: scripts/uat.sh online T3

Online, so testers can take part from their own computer (each tester gets a private link):
  scripts/uat.sh online T1 T2         start a copy for each tester and print their links (keeps what they have done so far)
  scripts/uat.sh online T1 --fresh    wipe T1's copy first (for a dry run, or to start them again)
  scripts/uat.sh links                print the links again
  scripts/uat.sh save T1              keep what T1 did, as for an in-person session
  scripts/uat.sh results              fill docs/uat/results/UAT results (online).xlsx from the testers' answers
  scripts/uat.sh stop                 stop everything (the links stop working)

How it is kept the same for every tester:
  - Pinned build. On the first start, the code (src/) is copied and the weekly refresh's data snapshot is noted, in
    data/uat/run. Later code changes or a weekly refresh do not reach the UAT copy until `pin` is run again.
  - Clean notes. `start` empties the copy's own data/notes (its notes database: decisions, notes, monitoring calls,
    outlines, new applicants, policy) and its second-opinion cache. The real data/notes is never read or written.
  - Clean browser. Chrome opens with its own new profile each time, so the officer name, role and options a tester
    set are not remembered for the next one. Use this window only; it is closed by the next `start` or `stop`.

Served on http://127.0.0.1:8003 (the real dashboard stays on 8001). data/uat is under data/, so git ignores it.

Online copies: each tester has their own folder (data/uat/testers/T1) with their own notes, served on 8011, 8012, ...
by scripts/uat_web/server.py (the dashboard plus a task page at /uat, behind a private key), and reached through a
Cloudflare quick tunnel (cloudflared; no account needed). The link is https://<random>.trycloudflare.com/uat?k=<key>;
without the key the tunnel shows nothing. The links last while this Mac is on, awake and online: online keeps the Mac
awake (caffeinate) until stop. If the Mac restarts, run online again: the testers' work is kept, but the links change.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
UAT = REPO / "data" / "uat"
RUN = UAT / "run"
CHROME_DIR = UAT / "chrome-profile"
SESSIONS = UAT / "sessions"
PID = UAT / "server.pid"
LOG = UAT / "server.log"
PORT = 8003
URL = f"http://127.0.0.1:{PORT}/"
PY = Path.home() / ".venvs" / "canopy" / "bin" / "python"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
TESTERS = UAT / "testers"
ONLINE = UAT / "online.json"
ONLINE_PORT = 8011
CLOUDFLARED = shutil.which("cloudflared") or "/opt/homebrew/bin/cloudflared"


def say(msg):
    print(msg, flush=True)


def pin(run=None, record=None):
    """Copy the code and link the current data snapshot into data/uat/run (or a tester's own run folder, which leaves
    every other copy running). Notes are not copied."""
    if run is None:
        stop(quiet=True)
    RUN_ = run or RUN
    snap_root = (REPO / "data" / "live" / "current").resolve()
    if not (snap_root / "data").is_dir():
        sys.exit(f"No data snapshot at {snap_root}")
    if RUN_.exists():
        shutil.rmtree(RUN_)
    (RUN_ / "data").mkdir(parents=True)
    shutil.copytree(REPO / "src", RUN_ / "src", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    # Code that finds files next to itself (IC reader, plot finder, config) looks in RUN, so link those in.
    os.symlink(REPO / "config", RUN_ / "config")
    os.symlink(REPO / "tools", RUN_ / "tools")
    os.symlink((snap_root / "notebooks").resolve() if (snap_root / "notebooks").exists() else REPO / "notebooks",
               RUN_ / "notebooks")
    for entry in sorted((snap_root / "data").iterdir()):
        if entry.name in ("notes", "ask", "e4") or entry.name.startswith("."):
            continue
        os.symlink(entry.resolve(), RUN_ / "data" / entry.name)
    if (REPO / "data" / "bin").is_dir() and not (RUN_ / "data" / "bin").exists():
        os.symlink(REPO / "data" / "bin", RUN_ / "data" / "bin")
    commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "src"], capture_output=True,
                           text=True).stdout.strip()
    (record or UAT / "pinned.json").write_text(json.dumps({
        "pinned_at": datetime.now().isoformat(timespec="seconds"), "commit": commit,
        "uncommitted_code_changes": bool(dirty), "snapshot": str(snap_root)}, indent=1))
    say(f"Pinned code {commit}{' (with uncommitted changes)' if dirty else ''} and data snapshot {snap_root.name}.")


def running_pid():
    try:
        pid = int(PID.read_text())
        os.kill(pid, 0)
        return pid
    except (FileNotFoundError, ValueError, ProcessLookupError, PermissionError):
        return None


def close_browser():
    subprocess.run(["pkill", "-f", f"--user-data-dir={CHROME_DIR}"], capture_output=True)
    for _ in range(20):
        if subprocess.run(["pgrep", "-f", f"--user-data-dir={CHROME_DIR}"], capture_output=True).returncode:
            break
        time.sleep(0.25)


def stop(quiet=False):
    """Stop everything: the online copies and the in-person copy."""
    stop_online(quiet)
    stop_local(quiet)


def stop_local(quiet=False):
    close_browser()
    pid = running_pid()
    if pid:
        os.kill(pid, signal.SIGTERM)
        for _ in range(40):
            if not running_pid():
                break
            time.sleep(0.25)
    PID.unlink(missing_ok=True)
    if not quiet:
        say("UAT copy stopped." if pid else "UAT copy was not running.")


def reset():
    """Empty the copy's notes and second-opinion cache, and forget the last tester's browser."""
    for d in (RUN / "data" / "notes", RUN / "data" / "ask"):
        if d.is_symlink():
            sys.exit(f"Refusing to reset: {d} is a link, not the UAT copy's own folder.")
        if d.exists():
            shutil.rmtree(d)
    (RUN / "data" / "notes").mkdir()
    if CHROME_DIR.exists():
        shutil.rmtree(CHROME_DIR)


def serve():
    env = dict(os.environ, PYTHONPATH=str(RUN / "src"))
    code = ("import sys; sys.path.insert(0, 'src'); import uvicorn; "
            f"uvicorn.run('canopy.reports.api:app', host='127.0.0.1', port={PORT})")
    with open(LOG, "a") as log:
        log.write(f"\n--- start {datetime.now().isoformat(timespec='seconds')} ---\n")
        p = subprocess.Popen([str(PY), "-c", code], cwd=RUN, env=env, stdout=log, stderr=subprocess.STDOUT,
                             start_new_session=True)
    PID.write_text(str(p.pid))
    for _ in range(240):
        try:
            if urllib.request.urlopen(URL + "api/portfolio", timeout=5).status == 200:
                return True
        except Exception:
            pass
        if p.poll() is not None:
            break
        time.sleep(0.5)
    sys.exit(f"The UAT copy did not start. See {LOG}")


def open_browser():
    CHROME_DIR.mkdir(parents=True, exist_ok=True)
    subprocess.Popen([CHROME, f"--user-data-dir={CHROME_DIR}", "--no-first-run", "--no-default-browser-check",
                      "--disable-features=Translate", "--start-maximized", "--new-window", URL],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def start(keep=False):
    if not (UAT / "pinned.json").exists():
        pin()
    stop_local(quiet=True)
    if not keep:
        reset()
    serve()
    open_browser()
    p = json.loads((UAT / "pinned.json").read_text())
    say(f"UAT copy running on {URL} ({'kept the last state' if keep else 'clean state'}; "
        f"code {p['commit']}, data {Path(p['snapshot']).name}). A fresh Chrome window is opening.")


# Where each kind of record lives: a table of the notes database (data/notes/canopy.db, since 5 Dec 2026), or the JSON
# file it was kept in before (a session saved earlier, or a copy whose server still runs the older code).
_TABLES = {"officer_calls.json": "SELECT case_id AS plot, call, reason FROM decisions ORDER BY rowid",
           "case_notes.json": "SELECT case_id AS plot, text FROM case_notes ORDER BY rowid",
           "monitor_calls.json": "SELECT id FROM monitor_calls", "new_applicants.json": "SELECT id FROM applicants",
           "case_outlines.json": "SELECT id FROM fields"}


def _saved_rows(folder: Path, name: str) -> list:
    db = folder / "canopy.db"
    if db.exists():
        import sqlite3
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute(_TABLES[name])]
        finally:
            con.close()
    f = folder / name
    return json.loads(f.read_text()) if f.exists() else []


def save(label):
    notes = TESTERS / label / "data" / "notes" if (TESTERS / label).is_dir() else RUN / "data" / "notes"
    if not notes.exists():
        sys.exit("Nothing to save: the UAT copy has no notes folder yet.")
    safe = "".join(c for c in label if c.isalnum() or c in "-_") or "tester"
    dest = SESSIONS / f"{safe}_{datetime.now():%Y-%m-%d_%H%M}"
    shutil.copytree(notes, dest)
    summary = [f"Session {safe}, saved {datetime.now():%d %b %Y %H:%M}"]
    for name, what in (("officer_calls.json", "decisions"), ("case_notes.json", "notes"),
                       ("monitor_calls.json", "monitoring calls"), ("new_applicants.json", "new applicants"),
                       ("case_outlines.json", "plot outlines")):
        rows = _saved_rows(dest, name)
        summary.append(f"  {what}: {len(rows)}")
        if name == "officer_calls.json":
            summary += [f"    {r.get('plot')}: {r.get('call') or 'withdrawn'}"
                        f"{' (reason: ' + r['reason'] + ')' if r.get('reason') else ''}" for r in rows]
        if name == "case_notes.json":
            summary += [f"    {r.get('plot')}: {r.get('text')}" for r in rows]
    a = dest / "uat_answers.json"
    if a.exists():
        ans = json.loads(a.read_text())
        summary.append(f"  online answers: {'sent ' + ans['submitted_at'] if ans.get('submitted_at') else 'not sent yet'}")
        for n, t in sorted(ans.get("tasks", {}).items(), key=lambda kv: int(kv[0])):
            mins = f", {t['seconds'] / 60:.1f} min" if t.get("seconds") is not None else ""
            summary.append(f"    task {n}: {t.get('outcome') or '-'}{mins}"
                           f"{' | answer: ' + t['answer'] if t.get('answer') else ''}"
                           f"{' | hard: ' + t['hard'] if t.get('hard') else ''}")
    (dest / "summary.txt").write_text("\n".join(summary) + "\n")
    say(f"Saved to {dest}\n" + "\n".join(summary))


# ------------------------------------------------------------------ online copies, one per tester
def _online():
    return json.loads(ONLINE.read_text()) if ONLINE.exists() else {}


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError, TypeError):
        return False


def pin_tester(code):
    """A tester's own pinned copy of today's code (data/uat/run_T3), for a later round: the shared pin, and every other
    tester's copy and link, stay as they are. Their folder is made fresh, linked to it."""
    if not code.replace("-", "").replace("_", "").isalnum():
        sys.exit(f"Tester codes are letters and numbers, like T3 (got {code!r}).")
    if code in _online():
        sys.exit(f"{code}'s copy is running. Stop it first, or pick a new tester code.")
    run = UAT / f"run_{code}"
    pin(run=run, record=UAT / f"pinned_{code}.json")
    if (TESTERS / code).exists():
        shutil.rmtree(TESTERS / code)
    make_tester_dir(code, fresh=True)
    say(f"{code} has their own copy. Start their link with: scripts/uat.sh online {code}")


def make_tester_dir(code, fresh):
    """The tester's own folder: links to the pinned copy (their own, if pin-tester made one) for everything except
    their notes and second-opinion cache."""
    d = TESTERS / code
    RUN = UAT / f"run_{code}" if (UAT / f"run_{code}").is_dir() else globals()["RUN"]
    if fresh and d.exists():
        shutil.rmtree(d)
    if d.exists():
        return False
    (d / "data" / "notes").mkdir(parents=True)
    for entry in sorted(RUN.iterdir()):
        if entry.name != "data":
            os.symlink(entry.resolve() if entry.is_symlink() else entry, d / entry.name)
    for entry in sorted((RUN / "data").iterdir()):
        if entry.name not in ("notes", "ask"):
            os.symlink(entry.resolve(), d / "data" / entry.name)
    return True


def start_online(codes, fresh=False):
    import secrets
    if not Path(CLOUDFLARED).exists():
        sys.exit("cloudflared is not installed. Run: brew install cloudflared")
    if not (UAT / "pinned.json").exists():
        pin()
    for code in codes:
        if not code.replace("-", "").replace("_", "").isalnum():
            sys.exit(f"Tester codes are letters and numbers, like T1 (got {code!r}).")
    state = _online()
    for code in codes:
        if code in state:
            _stop_one(state.pop(code))
    TESTERS.mkdir(parents=True, exist_ok=True)
    used = {v["port"] for v in state.values()}
    for code in codes:
        new = make_tester_dir(code, fresh)
        port = next(p for p in range(ONLINE_PORT, ONLINE_PORT + 50) if p not in used)
        used.add(port)
        key = (json.loads((TESTERS / code / ".key").read_text()) if (TESTERS / code / ".key").exists() and not new
               else secrets.token_urlsafe(16))
        (TESTERS / code / ".key").write_text(json.dumps(key))
        d = TESTERS / code
        env = dict(os.environ, PYTHONPATH=str(d / "src"), UAT_KEY=key, UAT_CODE=code, UAT_REPO=str(REPO),
                   UAT_PORT=str(port))
        log = open(d / "server.log", "a")
        log.write(f"\n--- start {datetime.now().isoformat(timespec='seconds')} ---\n")
        srv = subprocess.Popen([str(PY), str(REPO / "scripts" / "uat_web" / "server.py")], cwd=d, env=env, stdout=log,
                               stderr=subprocess.STDOUT, start_new_session=True)
        ok = False
        for _ in range(240):
            try:
                req = urllib.request.Request(f"http://127.0.0.1:{port}/api/portfolio",
                                             headers={"Cookie": f"canopy_uat={key}"})
                if urllib.request.urlopen(req, timeout=5).status == 200:
                    ok = True
                    break
            except Exception:
                pass
            if srv.poll() is not None:
                break
            time.sleep(0.5)
        if not ok:
            srv.kill()
            sys.exit(f"{code}'s copy did not start. See {d / 'server.log'}")
        tlog_path = d / "tunnel.log"
        tlog_path.write_text("")
        tun = subprocess.Popen([CLOUDFLARED, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
                               stdout=open(tlog_path, "a"), stderr=subprocess.STDOUT, start_new_session=True)
        url = None
        for _ in range(120):
            import re
            m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", tlog_path.read_text())
            if m:
                url = m.group(0)
                break
            if tun.poll() is not None:
                break
            time.sleep(0.5)
        if not url:
            os.killpg(srv.pid, signal.SIGTERM), tun.kill()
            busy = "429" in tlog_path.read_text()
            sys.exit(f"The tunnel for {code} did not start" + (": Cloudflare is limiting new links after several in a "
                     "row. Wait 10 to 15 minutes and run online again." if busy else f". See {tlog_path}"))
        for _ in range(150):   # a new tunnel's address takes a few seconds to reach the internet
            try:
                urllib.request.urlopen(url + "/uat", timeout=5)
                break
            except urllib.error.HTTPError:   # the key gate's "needs the link" page: the tunnel is up
                break
            except Exception:
                time.sleep(1)
        else:
            say(f"  (the link for {code} is not reachable yet; give it a minute or two, then check it opens before sending it)")
        state[code] = dict(port=port, server_pid=srv.pid, tunnel_pid=tun.pid, url=url,
                           link=f"{url}/uat?k={key}", started=datetime.now().isoformat(timespec="seconds"))
        say(f"{code}: {'new copy' if new else 'continuing where they left off'} on port {port}")
    if not any(_alive(v.get("caffeinate_pid")) for v in state.values()):
        caf = subprocess.Popen(["caffeinate", "-ims"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               start_new_session=True)
        for v in state.values():
            v["caffeinate_pid"] = caf.pid
    else:
        pid = next(v["caffeinate_pid"] for v in state.values() if _alive(v.get("caffeinate_pid")))
        for v in state.values():
            v["caffeinate_pid"] = pid
    ONLINE.write_text(json.dumps(state, indent=1))
    links()


def links():
    state = _online()
    if not state:
        say("No online copies are running. Start them with: scripts/uat.sh online T1 T2")
        return
    say("\nSend each tester their own link (it works only for them; keep it private):")
    for code, v in state.items():
        up = _alive(v["server_pid"]) and _alive(v["tunnel_pid"])
        say(f"  {code}: {v['link']}" + ("" if up else "   (NOT RUNNING: run online again)"))
    say("\nThe links work while this Mac is on, awake and online. The Mac is kept awake until `scripts/uat.sh stop`;"
        "\nkeep it plugged in with the lid open. Each tester's link changes if you run online for them again.")


def _stop_one(v):
    for k in ("tunnel_pid", "server_pid"):
        try:
            os.killpg(v[k], signal.SIGTERM)
        except (ProcessLookupError, PermissionError, KeyError):
            pass


def stop_online(quiet=False):
    state = _online()
    for v in state.values():
        _stop_one(v)
    for pid in {v.get("caffeinate_pid") for v in state.values()}:
        if _alive(pid):
            os.kill(pid, signal.SIGTERM)
    for _ in range(40):
        if not any(_alive(v.get(k)) for v in state.values() for k in ("server_pid", "tunnel_pid")):
            break
        time.sleep(0.25)
    ONLINE.unlink(missing_ok=True)
    if state and not quiet:
        say(f"Online copies stopped ({', '.join(state)}); their links no longer work. Their work is kept in {TESTERS}.")


def results():
    """Fill a copy of the results workbook from the testers' online answers (T1-T5)."""
    from openpyxl import load_workbook
    sys.path.insert(0, str(REPO / "notebooks"))
    import uat_content as C
    src = REPO / "docs" / "uat" / "forms" / "5 UAT results.xlsx"
    out_dir = REPO / "docs" / "uat" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    wb = load_workbook(src)
    nT = len(C.TESTERS)
    rows = {t["n"]: i for i, t in enumerate(C.TASKS, 2)}
    filled, comments_row = [], 2
    for j, code in enumerate(C.TESTERS):
        f = TESTERS / code / "data" / "notes" / "uat_answers.json"
        if not f.exists():
            continue
        A = json.loads(f.read_text())
        filled.append(code + ("" if A.get("submitted_at") else " (not sent yet)"))
        P = A.get("profile", {})
        ws = wb["Testers"]
        for col, v in zip(range(2, 9), [P.get("pseudonym"), P.get("gender"), P.get("age"), P.get("occupation"),
                                        int(P["years"]) if str(P.get("years", "")).isdigit() else P.get("years"), P.get("relationship"),
                                        (A.get("submitted_at") or A.get("saved_at") or "")[:10]]):
            ws.cell(j + 2, col, v or None)
        ws = wb["Tasks"]
        for n, t in A.get("tasks", {}).items():
            if n in rows and t.get("outcome"):
                ws.cell(rows[n], 4 + j, t["outcome"])
                if t.get("seconds") is not None:
                    ws.cell(rows[n], 4 + nT + j, round(t["seconds"] / 60, 1))
        ws = wb["Ratings"]
        keys = [f"ui{i + 1}" for i in range(len(C.UI))] + [f"use{i + 1}" for i in range(len(C.USE))]
        for r, k in enumerate(keys, 2):
            if A.get("ratings", {}).get(k):
                ws.cell(r, 4 + j, int(A["ratings"][k]))
        ws = wb["Functionality"]
        for i in range(len(C.FUNC)):
            v = A.get("func", {}).get(f"f{i + 1}")
            if v:
                ws.cell(i + 2, 3 + j, v)
        ws = wb["Comments"]
        sources = ["Form: liked most", "Form: would stop use", "Form: change first", "Form: other"]
        items = [(sources[i], (A.get("comments", {}).get(f"c{i + 1}") or "").strip()) for i in range(4)]
        items += [("Form: other", f"Task {n}: {t['hard'].strip()}") for n, t in
                  sorted(A.get("tasks", {}).items(), key=lambda kv: int(kv[0])) if (t.get("hard") or "").strip()]
        for source, text in items:
            if text:
                ws.cell(comments_row, 1, code), ws.cell(comments_row, 2, source), ws.cell(comments_row, 3, text)
                comments_row += 1
    if not filled:
        sys.exit("No online answers yet (looked for T1-T5 in data/uat/testers).")
    out = out_dir / "UAT results (online).xlsx"
    wb.save(out)
    say(f"Filled {out}\n  from: {', '.join(filled)}\n  Still yours to fill: Comments theme and severity, and any "
        f"in-person testers. Task answers typed by testers are in `scripts/uat.sh save <code>`.")


def status():
    p = UAT / "pinned.json"
    say(f"Pinned: {p.read_text().strip()}" if p.exists() else "Not pinned yet (the first start will pin).")
    pid = running_pid()
    say(f"Running on {URL} (pid {pid})." if pid else "Not running.")
    if _online():
        links()
    if SESSIONS.exists():
        say("Saved sessions: " + (", ".join(sorted(d.name for d in SESSIONS.iterdir() if d.is_dir())) or "none"))


if __name__ == "__main__":
    args = sys.argv[1:] or ["status"]
    cmd = args[0]
    if cmd == "start":
        start(keep="--keep" in args)
    elif cmd == "save":
        if len(args) < 2:
            sys.exit("Usage: scripts/uat.sh save T1")
        save(args[1])
    elif cmd == "stop":
        stop()
    elif cmd == "pin":
        pin()
    elif cmd == "pin-tester":
        if len(args) < 2:
            sys.exit("Usage: scripts/uat.sh pin-tester T3")
        pin_tester(args[1])
    elif cmd == "status":
        status()
    elif cmd == "online":
        codes = [a for a in args[1:] if not a.startswith("--")]
        if not codes:
            sys.exit("Usage: scripts/uat.sh online T1 T2 [--fresh]")
        start_online(codes, fresh="--fresh" in args)
    elif cmd == "links":
        links()
    elif cmd == "results":
        results()
    else:
        sys.exit(__doc__)
