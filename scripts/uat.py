"""A separate copy of the dashboard for user acceptance testing (UAT, 30 Nov 2026).

Every tester starts from the same state, and nothing a tester does reaches the real dashboard (port 8001) or its notes.

  scripts/uat.sh start        reset to a clean state and open a fresh browser window for the next tester
  scripts/uat.sh save T1      keep what tester T1 did (decisions, notes, new applicants) before the next reset
  scripts/uat.sh stop         stop the UAT copy and close its browser window
  scripts/uat.sh status       what is pinned, and whether the copy is running
  scripts/uat.sh pin          take a fresh copy of the code and data (only after a deliberate fix, between testers)

How it is kept the same for every tester:
  - Pinned build. On the first start, the code (src/) is copied and the weekly refresh's data snapshot is noted, in
    data/uat/run. Later code changes or a weekly refresh do not reach the UAT copy until `pin` is run again.
  - Clean notes. `start` empties the copy's own data/notes (decisions, notes, monitoring calls, outlines, new
    applicants, policy) and its second-opinion cache. The real data/notes is never read or written.
  - Clean browser. Chrome opens with its own new profile each time, so the officer name, role and options a tester
    set are not remembered for the next one. Use this window only; it is closed by the next `start` or `stop`.

Served on http://127.0.0.1:8003 (the real dashboard stays on 8001). data/uat is under data/, so git ignores it.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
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


def say(msg):
    print(msg, flush=True)


def pin():
    """Copy the code and link the current data snapshot into data/uat/run. Notes are not copied."""
    stop(quiet=True)
    snap_root = (REPO / "data" / "live" / "current").resolve()
    if not (snap_root / "data").is_dir():
        sys.exit(f"No data snapshot at {snap_root}")
    if RUN.exists():
        shutil.rmtree(RUN)
    (RUN / "data").mkdir(parents=True)
    shutil.copytree(REPO / "src", RUN / "src", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    # Code that finds files next to itself (IC reader, plot finder, config) looks in RUN, so link those in.
    os.symlink(REPO / "config", RUN / "config")
    os.symlink(REPO / "tools", RUN / "tools")
    os.symlink((snap_root / "notebooks").resolve() if (snap_root / "notebooks").exists() else REPO / "notebooks",
               RUN / "notebooks")
    for entry in sorted((snap_root / "data").iterdir()):
        if entry.name in ("notes", "ask", "e4") or entry.name.startswith("."):
            continue
        os.symlink(entry.resolve(), RUN / "data" / entry.name)
    if (REPO / "data" / "bin").is_dir() and not (RUN / "data" / "bin").exists():
        os.symlink(REPO / "data" / "bin", RUN / "data" / "bin")
    commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "src"], capture_output=True,
                           text=True).stdout.strip()
    (UAT / "pinned.json").write_text(json.dumps({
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
    stop(quiet=True)
    if not keep:
        reset()
    serve()
    open_browser()
    p = json.loads((UAT / "pinned.json").read_text())
    say(f"UAT copy running on {URL} ({'kept the last state' if keep else 'clean state'}; "
        f"code {p['commit']}, data {Path(p['snapshot']).name}). A fresh Chrome window is opening.")


def save(label):
    notes = RUN / "data" / "notes"
    if not notes.exists():
        sys.exit("Nothing to save: the UAT copy has no notes folder yet.")
    safe = "".join(c for c in label if c.isalnum() or c in "-_") or "tester"
    dest = SESSIONS / f"{safe}_{datetime.now():%Y-%m-%d_%H%M}"
    shutil.copytree(notes, dest)
    summary = [f"Session {safe}, saved {datetime.now():%d %b %Y %H:%M}"]
    for name, what in (("officer_calls.json", "decisions"), ("case_notes.json", "notes"),
                       ("monitor_calls.json", "monitoring calls"), ("new_applicants.json", "new applicants"),
                       ("case_outlines.json", "plot outlines")):
        f = dest / name
        rows = json.loads(f.read_text()) if f.exists() else []
        summary.append(f"  {what}: {len(rows)}")
        if name == "officer_calls.json":
            summary += [f"    {r.get('plot')}: {r.get('call') or 'withdrawn'}"
                        f"{' (reason: ' + r['reason'] + ')' if r.get('reason') else ''}" for r in rows]
        if name == "case_notes.json":
            summary += [f"    {r.get('plot')}: {r.get('text')}" for r in rows]
    (dest / "summary.txt").write_text("\n".join(summary) + "\n")
    say(f"Saved to {dest}\n" + "\n".join(summary))


def status():
    p = UAT / "pinned.json"
    say(f"Pinned: {p.read_text().strip()}" if p.exists() else "Not pinned yet (the first start will pin).")
    pid = running_pid()
    say(f"Running on {URL} (pid {pid})." if pid else "Not running.")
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
    elif cmd == "status":
        status()
    else:
        sys.exit(__doc__)
