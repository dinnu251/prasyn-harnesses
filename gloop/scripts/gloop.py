"""gloop: hold a Claude Code session to a goal until an independent reviewer approves the work.

State lives in <project>/.goal-loop/state-<session>.json, one file per session.
Commands (typed by the person):   start | status | clear   <session> <project>
Hooks (called by Claude Code):     on-stop | on-review      JSON on stdin
"""
import json, os, pathlib, re, shutil, subprocess, sys, tempfile, time

REVIEWER = "gloop:gloop-reviewer"
VERDICT = re.compile(r"^\W*GLOOP-VERDICT:\W*(APPROVED|CHANGES REQUESTED)\W*$", re.M)
BLOCKED = re.compile(r"^\W*GLOOP-BLOCKED:\s*(.+)$", re.M)
DEFAULT_MAX = 8


def folder(project):
    return pathlib.Path(project) / ".goal-loop"


def state_path(project, sid):
    return folder(project) / f"state-{sid}.json"


def goal_path(project, sid):
    return folder(project) / f"goal-{sid}.txt"


def safe_sid(sid):
    """A session id becomes part of a file name, so refuse anything that could be a path."""
    return sid if re.fullmatch(r"[A-Za-z0-9_-]{1,128}", sid or "") else ""


def save(path, data):
    """Write to a temp file and swap it in, so a crash can't leave half a state file."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def fingerprint(project):
    """Hash of the files as they are now: tracked plus untracked, minus ignored. None outside git.

    Uses a throwaway index and object folder, so the repo, its index and its staging area are untouched.
    Committing the same content gives the same hash; changing any file gives a new one.
    """
    def git(*args, env=None):
        return subprocess.run(["git", "-C", str(project), *args], env=env, capture_output=True, text=True, timeout=50)
    tmp = tempfile.mkdtemp(prefix="gloop-")
    try:
        objects = git("rev-parse", "--path-format=absolute", "--git-path", "objects")
        if objects.returncode:
            return None
        objects_tmp = os.path.join(tmp, "objects")
        os.mkdir(objects_tmp)
        env = {**os.environ, "GIT_INDEX_FILE": os.path.join(tmp, "index"), "GIT_OBJECT_DIRECTORY": objects_tmp,
               "GIT_ALTERNATE_OBJECT_DIRECTORIES": objects.stdout.strip()}
        top = git("rev-parse", "--show-toplevel").stdout.strip()
        added = subprocess.run(["git", "-C", top, "add", "-A"], env=env, capture_output=True, text=True, timeout=50)
        tree = git("write-tree", env=env)
        return None if added.returncode or tree.returncode else tree.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------- commands ----------

def start(sid, project):
    d = folder(project)
    d.mkdir(exist_ok=True)
    (d / ".gitignore").write_text("*\n", encoding="utf-8")      # keep loop state out of commits
    for old in d.glob("*-*.*"):                                  # left behind by sessions that died
        if time.time() - old.stat().st_mtime > 7 * 86400:
            old.unlink()
    try:
        limit = max(1, int(os.environ.get("GLOOP_MAX_ITERATIONS", DEFAULT_MAX)))
    except ValueError:
        limit = DEFAULT_MAX
    head = subprocess.run(["git", "-C", str(project), "rev-parse", "HEAD"], capture_output=True, text=True)
    release(sid, project)                                        # a new goal replaces an old one
    save(state_path(project, sid), {"iteration": 0, "max_iterations": limit, "base": head.stdout.strip() if not head.returncode else "", "approved": None})
    print(f"Loop armed. Limit: {limit} blocked stops.\nGoal file: {goal_path(project, sid)}")


def status(sid, project):
    p = state_path(project, sid)
    if not p.exists():
        return print("No active goal loop in this session.")
    s = json.loads(p.read_text(encoding="utf-8"))
    goal = goal_path(project, sid)
    ok = s.get("approved")
    review = "not approved yet" if not ok else "approved" if ok.get("tree") == fingerprint(project) else "approved, but files changed since"
    print(f"Blocked stops: {s['iteration']} of {s['max_iterations']}\nReview: {review}\nGoal: {goal.read_text(encoding='utf-8').strip() if goal.exists() else '(goal file not written yet)'}")


def release(sid, project):
    for p in (state_path(project, sid), goal_path(project, sid)):
        if p.exists():
            p.unlink()


def clear(sid, project):
    had = state_path(project, sid).exists()
    release(sid, project)
    print("Loop released by the person, without requiring approval." if had else "No active goal loop in this session.")


# ---------- hooks ----------

def out(**data):
    print(json.dumps(data))


def on_review(event, sid, project):
    """Record the reviewer's own verdict. Only the gloop reviewer subagent can set it."""
    p = state_path(project, sid)
    if event.get("agent_type") != REVIEWER or not p.exists():
        return
    text = event.get("last_assistant_message") or (event.get("tool_input") or {}).get("message") or ""
    found = VERDICT.findall(text)
    if not found:
        return                                                   # no verdict line is not an approval
    s = json.loads(p.read_text(encoding="utf-8"))
    s["approved"] = {"tree": fingerprint(project), "at": int(time.time())} if found[-1] == "APPROVED" else None
    save(p, s)


def on_stop(event, sid, project):
    p = state_path(project, sid)
    if not p.exists():
        return                                                   # this session has no loop, whatever others are doing
    try:
        s = json.loads(p.read_text(encoding="utf-8"))
        i, limit = int(s["iteration"]), int(s["max_iterations"])
    except (ValueError, KeyError, TypeError):
        release(sid, project)
        return out(systemMessage="gloop: the state file was damaged, so the loop is OFF and this work was NOT approved. Run /gloop:start again.")

    ok, changed = s.get("approved"), False
    if ok:
        if ok.get("tree") == fingerprint(project):
            release(sid, project)
            return out(systemMessage="gloop: released. The reviewer approved these exact files." if ok.get("tree") else
                       "gloop: released. The reviewer approved. This folder isn't a git repo, so later changes could not be checked.")
        changed = True

    # Work is still running in a subagent: the session will wake up again, so this is not the end of the turn.
    if any(t.get("type") in ("subagent", "workflow") for t in event.get("background_tasks") or []):
        return
    stuck = BLOCKED.findall(event.get("last_assistant_message") or "")
    if stuck:                                                    # let Claude ask the person; the loop stays armed
        return out(systemMessage=f"gloop: paused, NOT approved. Claude says: {stuck[-1].strip()[:300]}")
    if i >= limit:
        release(sid, project)
        return out(systemMessage=f"gloop: stopped after {limit} blocked stops. This work was NOT approved.")

    s["iteration"] = i + 1
    save(p, s)
    goal = goal_path(project, sid)
    text = goal.read_text(encoding="utf-8").strip() if goal.exists() else ""
    last = i + 1 >= limit
    out(decision="block", reason="\n".join(x for x in [
        f"gloop: this goal is not approved yet (blocked stop {i + 1} of {limit}).",
        f"GOAL: {text}" if text else f"The goal file is missing. Write the person's goal to {goal} first.",
        "The reviewer approved earlier, but files changed after that, so the approval no longer counts." if changed else "",
        "1. Run the real thing end to end: the page in a browser, the real API call, the real command. Passing unit tests alone is not enough.",
        "2. Fix what fails and run it again.",
        f"3. Have the {REVIEWER} subagent review it. Give it the goal file {goal}" + (f" and the starting commit {s['base']}." if s.get("base") else "."),
        "4. Once it approves, stop without changing any more files. The loop releases itself.",
        "If you need the person, or the goal can't be met, end your message with a line 'GLOOP-BLOCKED: <reason>'.",
        "This is the last blocked stop. If it still isn't approved, say plainly what works and what doesn't." if last else "",
    ] if x))


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd in ("on-stop", "on-review"):
        try:
            event = json.loads(sys.stdin.buffer.read().decode("utf-8"))    # Windows would guess another encoding
        except ValueError:
            event = {}
        sid = safe_sid(event.get("session_id"))
        # The project folder, not the current one: Claude may have moved into a subfolder.
        project = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
        if sid:
            (on_stop if cmd == "on-stop" else on_review)(event, sid, project)
        return 0
    if cmd in ("start", "status", "clear") and len(argv) == 4:
        sid = safe_sid(argv[2])
        if not sid:
            print("gloop: Claude Code did not pass a session id, so nothing was done. Update Claude Code and try again.")
            return 0
        {"start": start, "status": status, "clear": clear}[cmd](sid, argv[3])
        return 0
    print("usage: gloop.py start|status|clear <session> <project>   or   on-stop|on-review < event.json")
    return 2


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
