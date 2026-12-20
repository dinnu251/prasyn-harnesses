"""python3 -m unittest discover -s proof-setup/tests"""
import json, pathlib, shutil, subprocess, tempfile, unittest

BASH = shutil.which("bash")  # the first on PATH, as Claude Code uses. Plain "bash" can start WSL on Windows.
SH = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "run.sh"
GOOD = {"permissions": {"ask": ["Bash(git push *)"], "deny": ["Read(./.env)"]}, "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "(npm run typecheck) 1>&2 || exit 2"}]}]}}


class ProofSetup(unittest.TestCase):
    def run_on(self, files):
        d = pathlib.Path(tempfile.mkdtemp(prefix="proof setup ")); self.addCleanup(shutil.rmtree, d, True)
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        for n, t in files.items():
            (d / n).parent.mkdir(parents=True, exist_ok=True); (d / n).write_text(t if isinstance(t, str) else json.dumps(t))
        r = subprocess.run([BASH, str(SH), str(d), "--json"], capture_output=True, text=True, encoding="utf-8"); self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout); return {s["id"]: s for s in out["steps"]}, out

    def test_empty_repo(self):
        s, out = self.run_on({"a.txt": "x"})
        self.assertEqual({k: v["state"] for k, v in s.items()}, {"md": "open", "rule": "ask", "skill": "ask", "cmd": "open", "stop": "open", "rev": "ask", "env": "open", "push": "open", "cap": "ask", "use": "ask"})
        self.assertIsNone(out["suggested_check"])

    def test_good_repo(self):
        s, out = self.run_on({"CLAUDE.md": "# Commands\n- Check: npm run typecheck\n", ".claude/settings.json": GOOD, ".claude/rules/api.md": "x", ".claude/skills/release/SKILL.md": "x",
                              "package.json": {"scripts": {"typecheck": "tsc --noEmit"}}, "ci.sh": "claude -p 'x' --max-turns 5\n"})
        self.assertEqual([k for k, v in s.items() if v["state"] != "done"], ["rev", "use"]); self.assertEqual(out["suggested_check"], "npm run typecheck")

    def test_hook_that_cannot_block(self):
        bad = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "npm test"}]}]}}
        s, _ = self.run_on({".claude/settings.json": bad}); self.assertEqual(s["stop"]["state"], "open"); self.assertIn("can't block", s["stop"]["detail"])

    def test_long_file_allow_all_and_bare_run(self):
        s, _ = self.run_on({"CLAUDE.md": "x\n" * 260, ".claude/settings.json": {"permissions": {"allow": ["Bash"]}}, "nightly.sh": "# claude -p commented\nclaude -p 'fix it'\n"})
        self.assertIn("260 lines", s["md"]["detail"]); self.assertEqual(s["md"]["state"], "open"); self.assertIn("allow rule", s["push"]["detail"]); self.assertIn("nightly.sh", s["cap"]["detail"])

    def test_broken_json_and_unignored_env(self):
        _, out = self.run_on({".claude/settings.json": "{oops", ".env": "A=1"})
        self.assertEqual(len(out["problems"]), 2)

    def test_lockfile_picks_the_right_tool(self):
        for lock, tool in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lock", "bun")):
            _, out = self.run_on({"package.json": {"scripts": {"test": "vitest run"}}, lock: ""}); self.assertEqual(out["suggested_check"], f"{tool} run test")
        _, out = self.run_on({"package.json": {"scripts": {"test": 'echo "Error: no test specified" && exit 1'}}}); self.assertIsNone(out["suggested_check"])


if __name__ == "__main__":
    unittest.main()
