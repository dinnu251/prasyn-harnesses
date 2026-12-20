"""Drives gloop the way Claude Code does: real launcher, real JSON on stdin, a real git repo.
Run:  python3 -m unittest discover -s gloop/tests
"""
import json, os, pathlib, shutil, subprocess, tempfile, time, unittest

BASH = shutil.which("bash")  # the first on PATH, as Claude Code uses. Plain "bash" can start WSL on Windows.
SH = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "gloop.sh"
OK, NO = "Looks right.\n\nGLOOP-VERDICT: APPROVED", "1. broken\n\nGLOOP-VERDICT: CHANGES REQUESTED"


def drop(path):
    """Git marks its files read-only, and Windows won't delete those until that is lifted."""
    for f in pathlib.Path(path).rglob("*"):
        try:
            if f.is_file() and not f.is_symlink(): f.chmod(0o666)
        except FileNotFoundError:  # git's own background clean-up got there first
            pass
    shutil.rmtree(path, True)

class Gloop(unittest.TestCase):
    def setUp(self):
        self.p = pathlib.Path(tempfile.mkdtemp(prefix="gloop test "))      # a space in the path, on purpose
        self.addCleanup(drop, self.p)
        self.git("init", "-q"); self.git("config", "user.email", "t@example.com"); self.git("config", "user.name", "t")
        (self.p / "app.txt").write_text("one"); self.git("add", "-A"); self.git("commit", "-qm", "start")

    def git(self, *a):
        return subprocess.run(["git", "-C", str(self.p), *a], check=True, capture_output=True, text=True, encoding="utf-8").stdout

    def sh(self, *a, stdin="", env=None, cwd=None):
        e = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.p), **(env or {})}
        r = subprocess.run([BASH, str(SH), *a], input=stdin, capture_output=True, text=True, encoding="utf-8", env=e, cwd=cwd or self.p)
        self.assertEqual(r.returncode, 0, r.stderr); self.assertEqual(r.stderr, "")
        return r.stdout

    def start(self, sid="A", goal="make it work", **k):
        text = self.sh("start", sid, str(self.p), **k)
        (self.p / f".goal-loop/goal-{sid}.txt").write_text(goal)
        return text

    def stop(self, sid="A", msg="done", tasks=(), **k):
        o = self.sh("on-stop", stdin=json.dumps({"session_id": sid, "cwd": str(self.p), "last_assistant_message": msg, "background_tasks": list(tasks)}), **k)
        return json.loads(o) if o.strip() else {}

    def review(self, text, sid="A", who="gloop:gloop-reviewer", handback=False):
        e = {"session_id": sid, "cwd": str(self.p), "agent_type": who}
        e.update({"tool_input": {"message": text}} if handback else {"last_assistant_message": text})
        self.assertEqual(self.sh("on-review", stdin=json.dumps(e)), "")

    def blocked(self, r): self.assertEqual(r.get("decision"), "block", r)
    def allowed(self, r): self.assertNotIn("decision", r)

    def test_no_loop_no_effect(self):
        self.assertEqual(self.stop(), {})

    def test_blocks_until_reviewer_approves(self):
        self.assertIn("Loop armed", self.start())
        r = self.stop(); self.blocked(r); self.assertIn("make it work", r["reason"])
        self.review(NO); self.blocked(self.stop())
        self.review(OK); r = self.stop(); self.allowed(r); self.assertIn("released", r["systemMessage"])
        self.assertEqual(self.stop(), {})                                  # and the loop is gone

    def test_claiming_approval_is_not_approval(self):
        self.start(); self.blocked(self.stop(msg=OK))                      # the main agent says it
        self.review(OK, who="general-purpose"); self.blocked(self.stop())  # some other subagent says it
        self.review("I think this is APPROVED overall"); self.blocked(self.stop())   # no verdict line

    def test_later_change_cancels_approval(self):
        self.start(); self.review(OK); (self.p / "new.txt").write_text("sneaky")
        r = self.stop(); self.blocked(r); self.assertIn("no longer counts", r["reason"])
        self.review(OK); self.allowed(self.stop())

    def test_commit_of_approved_files_keeps_approval(self):
        self.start(); (self.p / "app.txt").write_text("two"); self.review(OK)
        self.git("add", "-A"); self.git("commit", "-qm", "work"); self.allowed(self.stop())

    def test_later_rejection_wins(self):
        self.start(); self.review(OK); self.review(NO); self.blocked(self.stop())

    def test_report_sent_by_handback(self):
        self.start(); self.review(OK, handback=True); self.allowed(self.stop())

    def test_sessions_do_not_touch_each_other(self):
        self.start("A", "goal a"); self.assertEqual(self.stop("B"), {})
        self.start("B", "goal b"); self.review(OK, "B"); self.blocked(self.stop("A")); self.allowed(self.stop("B"))

    def test_works_from_a_subfolder(self):
        (self.p / "src").mkdir(); self.start(); self.blocked(self.stop(cwd=self.p / "src"))

    def test_limit_ends_the_loop_as_not_approved(self):
        self.start(env={"GLOOP_MAX_ITERATIONS": "2"}); self.blocked(self.stop())
        self.assertIn("last blocked stop", self.stop()["reason"])
        r = self.stop(); self.allowed(r); self.assertIn("NOT approved", r["systemMessage"])

    def test_blocked_marker_pauses_but_stays_armed(self):
        self.start(); r = self.stop(msg="I need a key.\nGLOOP-BLOCKED: no API key")
        self.allowed(r); self.assertIn("no API key", r["systemMessage"]); self.blocked(self.stop())

    def test_running_subagent_is_not_a_stop(self):
        self.start(); self.assertEqual(self.stop(tasks=[{"type": "subagent"}]), {})
        self.blocked(self.stop(tasks=[{"type": "shell"}]))                 # a dev server must not open the gate

    def test_damaged_state_is_reported(self):
        self.start(); (self.p / ".goal-loop/state-A.json").write_text("{bad")
        self.assertIn("NOT approved", self.stop()["systemMessage"])

    @unittest.skipIf(os.name == "nt", "builds a fake PATH with symlinks")
    def test_skips_broken_python3(self):
        b = self.p / "bin"; b.mkdir(); (b / "python3").write_text("#!/bin/sh\nexit 49\n"); (b / "python3").chmod(0o755)
        os.symlink(shutil.which("python3"), b / "python")
        env = {"PATH": f"{b}:{os.environ['PATH']}"}
        self.start(env=env); self.blocked(self.stop(env=env))

    def test_git_is_left_alone(self):
        (self.p / "staged.txt").write_text("s"); self.git("add", "staged.txt"); (self.p / "app.txt").write_text("edit")
        before = self.git("status", "--porcelain"), self.git("count-objects")
        self.start(); self.review(OK)
        self.assertEqual(before, (self.git("status", "--porcelain"), self.git("count-objects")))

    def test_outside_git(self):
        drop(self.p / ".git"); self.start(); self.blocked(self.stop()); self.review(OK)
        self.assertIn("isn't a git repo", self.stop()["systemMessage"])

    def test_status_clear_and_bad_session(self):
        self.start(); self.assertIn("not approved yet", self.sh("status", "A", str(self.p)))
        self.assertIn("without requiring approval", self.sh("clear", "A", str(self.p))); self.assertEqual(self.stop(), {})
        self.assertIn("nothing was done", self.sh("start", "../../x", str(self.p)))


if __name__ == "__main__":
    unittest.main()
