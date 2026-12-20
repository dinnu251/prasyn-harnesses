"""proof-setup: see how a repo is set up for Claude Code, against ten steps. Reads files only and changes nothing.

    proof_setup.py [folder] [--json]

Each step is  done  (the files show it),  open  (they show it's missing) or  ask  (files can't settle it).
"done" means configured, not proven: the skill runs each step's test.
"""
import argparse, json, os, pathlib, re, subprocess, sys

# A command that passes or fails, per project file that suggests it
CHECK = re.compile(r"\b(?:tsc|vitest|jest|pytest|mypy|ruff|eslint|biome|cargo (?:test|check|clippy)|go (?:test|vet)|phpunit|rspec|(?:npm|pnpm|yarn|bun)(?: run)? (?:test|typecheck|type-check|lint|check)|make (?:test|check|lint))\b")
SKIP = {"node_modules", ".git", "dist", "build", ".next", "vendor", ".venv", "venv"}


def load(path, problems):
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except ValueError as e:
        problems.append(f"{path.name} is not valid JSON, so Claude Code can't use it: {e}")
        return {}


def suggest_check(root, problems):
    """The strictest check this project already has, or None."""
    pkg = load(root / "package.json", problems)
    scripts = pkg.get("scripts") or {}
    tool = "pnpm" if (root / "pnpm-lock.yaml").exists() else "yarn" if (root / "yarn.lock").exists() else "bun" if any((root / f).exists() for f in ("bun.lock", "bun.lockb")) else "npm"
    for s in ("typecheck", "type-check", "check", "test", "lint"):
        if s in scripts and "no test specified" not in scripts[s]:
            return f"{tool} run {s}"
    if (root / "tsconfig.json").exists():
        return "npx tsc --noEmit"
    py = (root / "pyproject.toml").read_text(encoding="utf-8", errors="replace") if (root / "pyproject.toml").exists() else ""
    if "pytest" in py or (root / "pytest.ini").exists():
        return "pytest -q"
    return "cargo check" if (root / "Cargo.toml").exists() else "go vet ./..." if (root / "go.mod").exists() else None


def unattended(root):
    """Scripts that run Claude with nobody watching, and whether they set a limit."""
    hits = []
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP]
        for f in files:
            p = pathlib.Path(d) / f
            if p.suffix in {".sh", ".yml", ".yaml", ".json", ".ps1"} or f == "Makefile":
                try:
                    text = p.read_text(encoding="utf-8", errors="replace") if p.stat().st_size < 300_000 else ""
                except OSError:
                    continue
                for line in text.splitlines():
                    if re.search(r"\bclaude\b[^\n]*\s(?:-p|--print)\b", line) and not line.lstrip().startswith("#"):
                        hits.append((p.relative_to(root).as_posix(), bool(re.search(r"--max-(?:turns|budget-usd)", line))))
    return hits


def audit(root):
    root, problems, steps = pathlib.Path(root).resolve(), [], []
    def step(id, title, state, detail, test):
        steps.append({"id": id, "title": title, "state": state, "detail": detail, "test": test})

    md = next((p for p in (root / "CLAUDE.md", root / ".claude/CLAUDE.md") if p.is_file()), None)
    text = md.read_text(encoding="utf-8", errors="replace") if md else ""
    lines = len(text.splitlines())
    merged = [load(root / ".claude/settings.json", problems), load(root / ".claude/settings.local.json", problems)]
    perms = {k: [r for s in merged for r in ((s.get("permissions") or {}).get(k) or [])] for k in ("allow", "ask", "deny")}
    stops = [h for s in merged for g in ((s.get("hooks") or {}).get("Stop") or []) for h in (g.get("hooks") or [])]
    check = suggest_check(root, problems)
    rules, skills = list((root / ".claude/rules").rglob("*.md")), list((root / ".claude/skills").glob("*/SKILL.md"))

    step("md", "A short CLAUDE.md", "open" if not md or lines > 200 else "done",
         "There is none." if not md else f"{lines} lines." + (" Cut it below 200: every line is read in every session." if lines > 200 else ""), "Run /context all and find CLAUDE.md in the list.")
    step("rule", "One-folder rules kept apart", "done" if rules else "ask", f"{len(rules)} rule file(s) in .claude/rules." if rules else "None found. Only needed if a rule applies to one part of the code.",
         "Ask for a change in that folder and see the rule followed.")
    step("skill", "Repeated jobs saved as skills", "done" if skills else "ask", f"{len(skills)} skill(s): " + ", ".join(sorted(p.parent.name for p in skills)[:6]) if skills else "None found. Only needed if you explain the same job often.",
         "Type the skill's name on a test branch and watch it follow the steps.")
    found = CHECK.search(text)
    step("cmd", "The check command is written down", "done" if found else "open", f"CLAUDE.md mentions '{found[0]}'." if found else "CLAUDE.md names no command that passes or fails." + (f" This project has: {check}" if check else " No test, type check or linter found either, so add one first."),
         "Ask for a small change. Claude runs the check without being told.")
    blocks = [h for h in stops if h.get("type") != "command" or re.search(r"exit 2|\.(?:sh|py|js|mjs|ts)\b", h.get("command", ""))]
    step("stop", "A Stop hook enforces the check", "done" if blocks else "open", "A Stop hook is set." if blocks else "A Stop hook runs, but nothing in it exits with code 2, so it can't block." if stops else "No Stop hook, so the check is only a request.",
         "Ask for a change that breaks the check. Claude gets the error back and keeps working.")
    step("rev", "Someone else reviews the change", "done" if list((root / ".claude/agents").glob("*review*.md")) else "ask", "Files can't show whether you use /code-review or the gloop plugin.", "Plant an obvious bug on a test branch and see it reported.")
    env = any(re.match(r"Read\(.*\.env", r) for r in perms["deny"])
    step("env", "Secrets are off limits", "done" if env else "open", "A deny rule covers .env." if env else "No deny rule covers .env files.", "Ask Claude to open .env with the Read tool. The call is blocked.")
    push = [r for k in ("ask", "deny") for r in perms[k] if re.search(r"git push|^Bash$|git \*", r)]
    open_push = [r for r in perms["allow"] if re.fullmatch(r"Bash(?:\((?:\*|git \*|git push.*)\))?", r)]
    step("push", "It asks before pushing code", "done" if push else "open", "A rule covers git push." if push else "No rule covers git push." + (f" An allow rule lets it through: {open_push[0]}" if open_push else ""), "Ask it to push a test branch. You get a prompt first.")
    runs = unattended(root); bare = sorted({f for f, ok in runs if not ok})
    step("cap", "Unattended runs have a limit", "open" if bare else "done" if runs else "ask", "No --max-turns or --max-budget-usd in: " + ", ".join(bare) if bare else "Every scripted run sets one." if runs else "No scripts here run Claude. If one does elsewhere, set both limits there.",
         "Set --max-turns 1 on a longer job and watch it stop early.")
    servers = list((load(root / ".mcp.json", problems).get("mcpServers") or {}))
    step("use", "Only useful servers are connected", "ask", (f"This repo connects {len(servers)}: {', '.join(servers[:8])}." if servers else "This repo connects none.") + " Your own settings may add more.", "Run /usage and /mcp, and turn off what you don't use.")
    ignored = True
    if (root / ".env").exists():
        r = subprocess.run(["git", "-C", str(root), "check-ignore", "-q", ".env"], capture_output=True)
        ignored = r.returncode != 1
    if not ignored:
        problems.append(".env exists and git does not ignore it. Add it to .gitignore before the next commit.")
    return {"folder": str(root), "suggested_check": check, "problems": problems, "steps": steps}


def main():
    a = argparse.ArgumentParser(description="Check a repo's Claude Code set-up against ten steps.")
    a.add_argument("folder", nargs="?", default="."); a.add_argument("--json", action="store_true")
    o = a.parse_args()
    if not os.path.isdir(o.folder):
        print(f"proof-setup: no such folder: {o.folder}"); return 2
    r = audit(o.folder)
    if o.json:
        print(json.dumps(r, indent=2)); return 0
    n = {s: sum(x["state"] == s for x in r["steps"]) for s in ("done", "open", "ask")}
    print(f"Set-up: {n['done']} in place, {n['open']} missing, {n['ask']} to ask about. 'In place' means configured, not yet tested.")
    for p in r["problems"]:
        print(f"! {p}")
    for x in r["steps"]:
        print(f"[{x['state']:<4}] {x['title']}: {x['detail']}")
    if r["suggested_check"]:
        print(f"Check to use: {r['suggested_check']}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
