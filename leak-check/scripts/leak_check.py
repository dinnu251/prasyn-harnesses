"""leak-check: a read-only look at a repo for mistakes common in AI-built web apps.

It reads files and git history. It changes nothing, sends nothing, and never prints a whole secret.
A finding is a place to look, not proof. Exit code: 0 finished, 1 with --fail-on if something that serious was found.

    leak_check.py [folder] [--json] [--fail-on high|medium]

Put  leak-check: ignore  in a comment on a line to skip that line.
"""
import argparse, base64, json, os, pathlib, re, subprocess, sys

SKIP = {"node_modules", ".git", "dist", "build", ".next", ".nuxt", ".svelte-kit", "vendor", "venv", ".venv", "__pycache__", "coverage", ".vercel", ".wrangler", ".goal-loop"}
CODE = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".vue", ".svelte", ".php", ".rb", ".go"}
TEST = re.compile(r"(^|/)(tests?|__tests__|fixtures?|examples?|e2e|mocks?|__mocks__)(/|$)|\.(test|spec)\.|(^|/)test_[^/]*\.py$", re.I)
LEVEL = {"high": 3, "medium": 2, "low": 1}

SECRETS = [
    ("Anthropic key", r"sk-ant-[\w-]{20,}"), ("Stripe live key", r"\b[sr]k_live_[A-Za-z0-9]{16,}"),
    ("OpenAI key", r"\bsk-(?:proj-|svcacct-)?(?!ant-)[A-Za-z0-9_-]{32,}"), ("Supabase secret key", r"\bsb_secret_[\w-]{20,}"),
    ("AWS access key", r"\bAKIA[0-9A-Z]{16}\b"), ("GitHub token", r"\b(?:gh[posru]_[A-Za-z0-9]{36,}|github_pat_\w{40,})"),
    ("Slack token", r"\bxox[abpr]-[\w-]{20,}"), ("Telegram bot token", r"\b\d{8,10}:AA[\w-]{33}\b"),
    ("Private key", r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]
JWT = re.compile(r"\beyJ[\w-]{10,}\.(eyJ[\w-]{10,})\.[\w-]{10,}")
PUBLIC_SECRET = re.compile(r"\b(?:NEXT_PUBLIC|VITE|REACT_APP|EXPO_PUBLIC|NUXT_PUBLIC|GATSBY|PUBLIC)_\w*(?:SECRET|SERVICE_ROLE|PRIVATE|PASSWORD)\w*")
SQL_JOIN = re.compile(r"\b(?:query|execute|exec|raw|unsafe|prepare|all|get|run|\$queryRawUnsafe|\$executeRawUnsafe)\(\s*`[^`]*\b(?:select|insert|update|delete)\b[^`]*\$\{", re.I | re.S)
SQL_PY = re.compile(r"\bexecute(?:many)?\(\s*(?:[rb]?f[\"']|[^)\n]*[\"']\s*(?:%|\+)\s*\w)[^\n]*", re.I)
MODEL_CALL = re.compile(r"\b(?:messages|completions|responses)\.(?:create|stream|parse)\(|\b(?:generateText|streamText|generateObject|streamObject)\(|\.generateContent(?:Stream)?\(|\.createChatCompletion\(|api\.(?:anthropic|openai)\.com/v1/")
OUT_LIMIT = re.compile(r"max_?(?:completion_|output_|new_)?tokens|maxOutputTokens", re.I)
TIMEOUT = re.compile(r"time_?out|AbortSignal|AbortController|maxDuration|deadline", re.I)
RETRY = re.compile(r"max_?retries|retry|backoff|tenacity|p-retry", re.I)
FALLBACK = re.compile(r"fallback|fall_back|failover|secondary_?model|backup_?model", re.I)
RATE = re.compile(r"rate_?-?limit|ratelimit|throttle|slowapi|too many requests|\b429\b", re.I)
AGENT = re.compile(r"while\s*\(?\s*(?:true|1)\b|while True|for\s*\(\s*;\s*;", re.I)
TOOLS = re.compile(r"tool_use|tool_calls|tools\s*[:=]")
STEPS = re.compile(r"max_?(?:steps|turns|iterations|rounds|loops)|stopWhen|stepCountIs", re.I)


class Scan:
    def __init__(self, root):
        self.root, self.found, self.read, self.skipped = pathlib.Path(root).resolve(), [], 0, 0
        self.is_git = self.git("rev-parse", "--is-inside-work-tree").strip() == "true"

    def git(self, *args):
        try:
            r = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True, errors="replace", timeout=60)
            return r.stdout if r.returncode == 0 else ""
        except (OSError, subprocess.TimeoutExpired):
            return ""

    def files(self):
        if self.is_git:                                         # tracked files, plus new ones that git doesn't ignore: what "git add ." would share
            self.tracked = {n for n in self.git("ls-files", "-z").split("\0") if n}
            names = self.tracked | {n for n in self.git("ls-files", "-z", "--others", "--exclude-standard").split("\0") if n}
        else:
            names = []
            for d, dirs, fs in os.walk(self.root):
                dirs[:] = [x for x in dirs if x not in SKIP]
                names += [os.path.relpath(os.path.join(d, f), self.root).replace(os.sep, "/") for f in fs]
        for n in sorted(names):
            p = self.root / n
            if SKIP & set(n.split("/")[:-1]) or p.is_symlink() or not p.is_file():
                continue
            if p.stat().st_size > 1_000_000 or re.search(r"(?:lock\.(?:json|yaml)|\.lock|\.min\.js|\.map|\.svg)$|^.*-lock\.", n):
                self.skipped += 1
                continue
            raw = p.read_bytes()
            if b"\0" in raw[:4096]:
                continue
            self.read += 1
            yield n, raw.decode("utf-8", "replace")

    def add(self, check, level, title, name, text, pos, why, show=None):
        """Record one place to look. show replaces the quoted line, so a secret is never repeated."""
        line = text.count("\n", 0, pos) + 1 if text else 0
        src = text.splitlines()[line - 1].strip() if text and line <= len(text.splitlines()) else ""
        if "leak-check: ignore" in src:
            return
        if TEST.search(name) and level != "low":
            level, why = "low", why + " It is in test or example code, so it may be harmless."
        self.found.append({"check": check, "level": level, "title": title, "file": name, "line": line, "quote": (show if show is not None else src)[:140], "why": why})

    def run(self):
        sql, models, webhooks, seen_rate, supabase = [], [], [], False, False
        for name, text in self.files():
            ext, low, base = pathlib.PurePosixPath(name).suffix.lower(), name.lower(), name.rsplit("/", 1)[-1]
            supabase = supabase or "supabase" in low or (base == "package.json" and "@supabase/" in text)
            if re.fullmatch(r"\.env(?:\..+)?|.+\.env", base) and not re.search(r"example|sample|template|dist", base):
                if self.is_git and name not in self.tracked:
                    self.add("git", "medium", "Environment file is not ignored by git", name, "", 0, "It is not in git yet, but the next 'git add .' would put it there. Add it to .gitignore first.")
                elif self.is_git:
                    self.add("git", "high", "Environment file is in git", name, "", 0, "Anyone with the repo has these values. Remove it from git and replace every key in it.")
            self.secrets(name, text)
            for m in PUBLIC_SECRET.finditer(text):
                self.add("bundle", "high", "Secret in a public variable", name, text, m.start(), f"{m[0]} is copied into the browser code because of its prefix. Move it to a server-only variable and replace the key.", m[0])
            if ext == ".sql":
                sql.append((name, text))
            if ext not in CODE:
                continue
            seen_rate = seen_rate or bool(RATE.search(text))
            self.code(name, text)
            if MODEL_CALL.search(text):
                models.append((name, text))
            if "webhook" in low:
                webhooks.append((name, text))
        self.history(); self.tables(sql, supabase); self.model_calls(models, seen_rate)
        for name, text in webhooks:
            if re.search(r"\bPOST\b|\.post\(|request\.(?:json|text|body)|req\.body", text) and not re.search(r"constructEvent|signature|hmac|timingSafeEqual|compare_digest|svix|verif", text, re.I):
                self.add("hook", "medium", "Webhook with no signature check in sight", name, text, 0, "Nothing in this file looks like a signature check. Unless another layer does it, anyone can send fake events.")
        self.found.sort(key=lambda f: (-LEVEL[f["level"]], f["check"], f["file"], f["line"]))
        return self

    def secrets(self, name, text):
        for label, rx in SECRETS:
            for m in re.finditer(rx, text):
                self.add("git" if self.is_git else "bundle", "high", label + " in a file", name, text, m.start(), "Replace this key now: deleting it from the file does not cancel it.", m[0][:7] + "... (hidden)")
        for m in JWT.finditer(text):
            try:
                body = json.loads(base64.urlsafe_b64decode(m[1] + "=" * (-len(m[1]) % 4)))
            except ValueError:
                continue
            if isinstance(body, dict) and body.get("role") == "service_role" and body.get("iss") == "supabase-demo":
                self.add("bundle", "low", "Supabase's public demo key", name, text, m.start(), "Every local Supabase install uses this key. Harmless on your machine: make sure no live project accepts it.", "eyJ... (hidden)")
            elif isinstance(body, dict) and body.get("role") == "service_role":
                self.add("bundle", "high", "Supabase service_role key in a file", name, text, m.start(), "This key skips every row level security policy. Keep it on the server and replace it.", "eyJ... (hidden)")

    def code(self, name, text):
        for m in SQL_JOIN.finditer(text):
            self.add("sql", "high", "Query built by joining text", name, text, m.start(), "A value is placed straight into the query. If a visitor can influence it, they can change the query. Use bound parameters.")
        if name.endswith(".py"):
            for m in SQL_PY.finditer(text):
                if re.search(r"select|insert|update|delete", m[0], re.I):
                    self.add("sql", "high", "Query built by joining text", name, text, m.start(), "Pass the value as a parameter to execute().")
        for m in re.finditer(r"(?:local|session)Storage\.setItem\(\s*[`\"'][^`\"']*(?:token|jwt|session|auth)[^`\"']*[`\"']", text, re.I):
            self.add("token", "medium", "Login token kept in browser storage", name, text, m.start(), "Any script on the page can read it. Prefer a cookie the server sets with HttpOnly, Secure and SameSite.")
        for m in re.finditer(r"[?&](?:access_token|refresh_token|token|jwt)=\$\{", text):
            self.add("token", "medium", "Token placed in a web address", name, text, m.start(), "Addresses end up in history, logs and referrer headers. Send tokens in a header or cookie. One-time email links are the usual exception.")
        for m in re.finditer(r"\b(?:console\.\w+|logger?\.\w+|print)\([^)\n]*\b(?:access_?token|refresh_?token|api_?key|password)\b", text, re.I):
            self.add("token", "medium", "Token or password may be written to logs", name, text, m.start(), "Check whether the value itself is logged, not only its name.")
        for m in re.finditer(r"\bjwt[_.]?decode\(|jwtDecode\(", text):
            self.add("token", "low", "Token decoded, maybe without checking it", name, text, m.start(), "Decoding is not verifying. Fine for display in the browser, not for deciding access on the server.")
        for m in re.finditer(r"dangerouslySetInnerHTML|\.innerHTML\s*=|v-html=|\{@html", text):
            if re.search(r"completion|message|answer|response|reply|markdown|\bai\b|output", text[max(0, m.start() - 200):m.end() + 200], re.I):
                self.add("output", "medium", "Text may be shown as HTML", name, text, m.start(), "If this can hold an AI answer or a visitor's text, it can run code in the page. Clean it or show it as text.")
        wild = re.search(r"Access-Control-Allow-Origin[\"']?\s*[,:]\s*[\"']\*[\"']|allow_origins\s*=\s*\[\s*[\"']\*", text, re.I)
        if wild:
            creds = re.search(r"Access-Control-Allow-Credentials[\"']?\s*[,:]\s*[\"']?true|allow_credentials\s*=\s*True", text, re.I)
            self.add("head", "medium" if creds else "low", "Any website may call this API", name, text, wild.start(), "Fine for public data. For private data, name the sites that may call it.")
        for m in re.finditer(r"(?:json|send|Response)\([^;\n]*\b(?:err|error|e)\.stack\b", text):
            self.add("err", "medium", "Stack trace sent to the visitor", name, text, m.start(), "Log it on the server and send a short message.")

    def history(self):
        if self.is_git:
            for n in sorted(set(self.git("log", "--all", "--diff-filter=A", "--name-only", "--format=", "--", ".env", "*.env", ".env.local", ".env.production", "*/.env", "*/.env.local", "*/.env.production").split())):
                if not (self.root / n).exists() or n not in self.git("ls-files", n):
                    self.add("git", "high", "Environment file is in git history", n, "", 0, "It was committed once, so its keys are still readable. Replace every key it held.")

    def tables(self, files, supabase):
        """Follow the migrations in name order, so a later fix or a later mistake counts."""
        if not supabase:
            return
        made, on = {}, {}
        ident = r"(?:\"?public\"?\.)?\"?(\w+)\"?"
        step = re.compile(rf"create\s+table\s+(?:if\s+not\s+exists\s+)?(?!\"?(?:auth|storage|private)\"?\.){ident}\s*\(|alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?{ident}\s+(enable|disable|force)\s+row\s+level|drop\s+table\s+(?:if\s+exists\s+)?{ident}", re.I)
        for name, text in files:
            text = re.sub(r"--[^\n]*", lambda m: " " * len(m[0]), text)                  # blank out comments, keep positions
            for m in step.finditer(text):
                if m[1]: made[m[1].lower()] = (name, text, m.start())
                elif m[2]: on[m[2].lower()] = m[3].lower() != "disable"
                elif m[4]: made.pop(m[4].lower(), None)
            for m in re.finditer(r"create\s+policy\b[^;]*;", text, re.I):
                p = m[0].lower()
                if not re.search(r"(?:using|check)\s*\(\s*\(?\s*true\s*\)?\s*\)", p) or re.search(r"\bto\s+\"?service_role", p):
                    continue
                read = re.search(r"\bfor\s+select\b", p)
                self.add("rows", "medium" if read else "high", "Policy lets everyone " + ("read" if read else "write"), name, text, m.start(), "using (true) allows every row. Right for public content, wrong for anything private." if read else "Anyone this policy applies to can add, change or delete any row.")
        for t, (name, text, pos) in sorted(made.items()):
            if not on.get(t):
                self.add("rows", "high", f"Table '{t}' has no row level security", name, text, pos, "No migration turns it on. With Supabase's usual access rights, anyone with the public key can read and write it. Confirm in the live project.")

    def model_calls(self, files, seen_rate):
        if not files:
            return
        joined = "\n".join(t for _, t in files)
        for name, text in files:
            m = MODEL_CALL.search(text)
            if not OUT_LIMIT.search(text):
                self.add("rate", "low", "AI call with no output limit in sight", name, text, m.start(), "Set a maximum output size, so one request can't run up a large bill.")
            if not TIMEOUT.search(text):
                self.add("time", "low", "AI call with no timeout in sight", name, text, m.start(), "Set one that is shorter than your host's own limit.")
            if TOOLS.search(text) and AGENT.search(text) and not STEPS.search(text):
                self.add("stop", "medium", "Agent loop with no step limit in sight", name, text, AGENT.search(text).start(), "A loop that calls tools needs a maximum number of steps in code.")
        name, text = files[0]; pos = MODEL_CALL.search(text).start()
        if not seen_rate:
            self.add("rate", "medium", "No per-user limit found anywhere", name, text, pos, "The repo calls an AI model, but nothing looks like a rate limit. One visitor could use up your budget.")
        if not RETRY.search(joined):
            self.add("retry", "low", "No retry setting found for AI calls", name, text, pos, "Many official libraries retry by default. Check what yours does with 429 replies and when it stops.")
        if not FALLBACK.search(joined):
            self.add("back", "low", "No fallback found for AI calls", name, text, pos, "Decide what people see when the provider is down.")


def report(s):
    if not s.read:
        return "leak-check found no files to read here, so nothing was checked. This is not a clean result. Run it on the folder that holds your code."
    n = {k: sum(f["level"] == k for f in s.found) for k in LEVEL}
    out = [f"leak-check read {s.read} files" + (f" and skipped {s.skipped} large or generated ones" if s.skipped else "") + f". Places to look: {n['high']} high, {n['medium']} medium, {n['low']} low."]
    if not s.is_git:
        out.append("This folder is not a git repo, so git history was not checked.")
    for level in LEVEL:
        rows = [f for f in s.found if f["level"] == level]
        if rows:
            shown, more = [], {}
            for f in rows:                                       # say a repeated low-level point once, then count it
                key = (f["check"], f["title"])
                if level == "low" and key in more:
                    more[key].append(f["file"])
                else:
                    more[key] = []; shown.append(f)
            out += ["", level.upper()] + [f"- [{f['check']}] {f['title']}: {f['file']}" + (f":{f['line']}" if f["line"] else "") + f"\n  {f['why']}" + (f"\n  > {f['quote']}" if f["quote"] else "") + (f"\n  Also in {len(more[(f['check'], f['title'])])} more place(s), listed with --json." if more[(f["check"], f["title"])] else "") for f in shown]
    return "\n".join(out)


def main():
    a = argparse.ArgumentParser(description="Read-only check for mistakes common in AI-built web apps.")
    a.add_argument("folder", nargs="?", default="."); a.add_argument("--json", action="store_true"); a.add_argument("--fail-on", choices=["high", "medium"])
    o = a.parse_args()
    if not os.path.isdir(o.folder):
        print(f"leak-check: no such folder: {o.folder}"); return 2
    s = Scan(o.folder).run()
    print(json.dumps({"files_read": s.read, "files_skipped": s.skipped, "git": s.is_git, "findings": s.found}, indent=2) if o.json else report(s))
    if not s.read:
        return 3                                                # the same code run.sh uses for "nothing was checked"
    return int(bool(o.fail_on and any(LEVEL[f["level"]] >= LEVEL[o.fail_on] for f in s.found)))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
