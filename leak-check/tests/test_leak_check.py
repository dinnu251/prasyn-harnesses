"""Builds a small leaky app and a clean one, and checks what is reported.   python3 -m unittest discover -s leak-check/tests"""
import base64, json, pathlib, shutil, subprocess, tempfile, unittest

BASH = shutil.which("bash")  # the first on PATH, as Claude Code uses. Plain "bash" can start WSL on Windows.
SH = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "run.sh"
b64 = lambda d: base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
STRIPE = "sk_" + "live_" + "Q" * 24                                              # joined here so this file holds no key-shaped text
SERVICE = ".".join([b64({"alg": "HS256", "typ": "JWT"}), b64({"role": "service_role", "iss": "supabase"}), "s" * 43])
ANON = ".".join([b64({"alg": "HS256", "typ": "JWT"}), b64({"role": "anon", "iss": "supabase"}), "s" * 43])

LEAKY = {
    "package.json": '{"dependencies":{"@supabase/supabase-js":"2"}}',
    ".env": "X=1\n", "src/pay.ts": f'const k = "{STRIPE}";\n', "src/db.ts": f'createClient(u, "{SERVICE}")\n',
    "src/env.ts": "const k = process.env.NEXT_PUBLIC_SUPABASE_SERVICE_ROLE_KEY\n",
    "src/q.ts": "await db.query(`SELECT * FROM users WHERE id = ${id}`)\n", "api/u.py": 'cur.execute(f"SELECT * FROM t WHERE id={x}")\n',
    "src/login.ts": "localStorage.setItem('access_token', t)\nconsole.log('login', accessToken)\n",
    "src/api/webhook/route.ts": "export async function POST(req) { const e = await req.json(); await save(e) }\n",
    "src/chat.ts": "while (true) { const r = await client.messages.create({ model, messages, tools: list }); }\n",
    "src/show.tsx": "<div dangerouslySetInnerHTML={{ __html: message.content }} />\n",
    "src/e.ts": "res.status(500).json({ error: err.stack })\n",
    "supabase/migrations/1.sql": "create table public.orders (id int);\ncreate table if not exists \"notes\" (id int);\nalter table notes enable row level security;\ncreate policy a on notes for all using (true);\ncreate policy b on notes for select using (true);\n",
}
CLEAN = {
    "package.json": '{"dependencies":{"@supabase/supabase-js":"2"}}', ".env.example": "STRIPE_KEY=\n", ".gitignore": ".env\n",
    "src/db.ts": f'createClient(u, "{ANON}")\n', "src/q.ts": "await sql`SELECT * FROM users WHERE id = ${id}`\nawait db.query('SELECT 1 WHERE id = $1', [id])\n",
    "src/api/webhook/route.ts": "export async function POST(req) { const e = stripe.webhooks.constructEvent(await req.text(), sig, s) }\n",
    "src/chat.ts": "await limiter.rateLimit(user); // fallback model below\nfor (let i = 0; i < maxSteps; i++) await client.messages.create({ max_tokens: 500 }, { timeout: 9000, maxRetries: 2 })\n",
    "src/ok.ts": "await db.query(`SELECT * FROM t WHERE a = ${CONST}`) // leak-check: ignore\n",
    "supabase/migrations/1.sql": "create table public.orders (id int);\n-- create table ghost (id int);\ncreate table old (id int);",
    "supabase/migrations/2.sql": "alter table public.orders enable row level security;\ndrop table old;\ncreate policy a on orders for select to authenticated using ((select auth.uid()) = user_id);\ncreate policy s on orders for all to service_role using (true);\n",
}


class LeakCheck(unittest.TestCase):
    def repo(self, files, git=True):
        d = pathlib.Path(tempfile.mkdtemp(prefix="leak check ")); self.addCleanup(shutil.rmtree, d, True)
        for n, t in files.items():
            (d / n).parent.mkdir(parents=True, exist_ok=True); (d / n).write_text(t)
        if git:
            for a in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"], ["add", "-A"], ["commit", "-qm", "x"]):
                subprocess.run(["git", "-C", str(d), *a], check=True)
        return d

    def scan(self, d, *a):
        return subprocess.run([BASH, str(SH), str(d), *a], capture_output=True, text=True, encoding="utf-8")

    def found(self, d):
        r = self.scan(d, "--json"); self.assertEqual(r.returncode, 0, r.stderr); return json.loads(r.stdout)["findings"]

    def test_leaky_app(self):
        got = {(f["check"], f["level"], f["file"]) for f in self.found(self.repo(LEAKY))}
        for want in [("git", "high", ".env"), ("git", "high", "src/pay.ts"), ("bundle", "high", "src/db.ts"), ("bundle", "high", "src/env.ts"),
                     ("sql", "high", "src/q.ts"), ("sql", "high", "api/u.py"), ("token", "medium", "src/login.ts"), ("hook", "medium", "src/api/webhook/route.ts"),
                     ("rows", "high", "supabase/migrations/1.sql"), ("rows", "medium", "supabase/migrations/1.sql"), ("stop", "medium", "src/chat.ts"),
                     ("rate", "medium", "src/chat.ts"), ("retry", "low", "src/chat.ts"), ("back", "low", "src/chat.ts"), ("time", "low", "src/chat.ts"),
                     ("output", "medium", "src/show.tsx"), ("err", "medium", "src/e.ts")]:
            self.assertIn(want, got)

    def test_right_tables_are_named(self):
        titles = [f["title"] for f in self.found(self.repo(LEAKY)) if f["check"] == "rows"]
        self.assertEqual(sorted(titles), ["Policy lets everyone read", "Policy lets everyone write", "Table 'orders' has no row level security"])

    def test_clean_app_has_no_findings(self):
        self.assertEqual([f for f in self.found(self.repo(CLEAN))], [])

    def test_secrets_are_never_printed(self):
        d = self.repo(LEAKY)
        for out in (self.scan(d).stdout, self.scan(d, "--json").stdout):
            self.assertNotIn(STRIPE, out); self.assertNotIn(SERVICE, out); self.assertNotIn("Q" * 8, out)

    def test_new_files_count_before_the_first_commit(self):
        d = self.repo({"src/pay.ts": f'const k = "{STRIPE}";\n', ".gitignore": "private/\n", "private/x.ts": f'const k = "{STRIPE}";\n', ".env": "K=1\n"}, git=False)
        subprocess.run(["git", "-C", str(d), "init", "-q"], check=True)
        got = {(f["title"], f["level"], f["file"]) for f in self.found(d)}
        self.assertIn(("Stripe live key in a file", "high", "src/pay.ts"), got)
        self.assertIn(("Environment file is not ignored by git", "medium", ".env"), got)
        self.assertFalse([f for f in got if f[2].startswith("private/")])                 # ignored files never leave the machine in a push

    def test_reading_nothing_is_not_a_pass(self):
        d = self.repo({}, git=False)
        for a in ((), ("--json",), ("--fail-on", "high")):
            self.assertEqual(self.scan(d, *a).returncode, 3)
        self.assertIn("This is not a clean result", self.scan(d).stdout); self.assertNotIn("0 high", self.scan(d).stdout)

    def test_deleted_env_is_found_in_history(self):
        d = self.repo({".env": "K=1", "a.txt": "a"})
        subprocess.run(["git", "-C", str(d), "rm", "-q", ".env"], check=True); subprocess.run(["git", "-C", str(d), "commit", "-qm", "rm"], check=True)
        self.assertEqual([f["title"] for f in self.found(d)], ["Environment file is in git history"])

    def test_demo_key_and_repeats(self):
        demo = ".".join([b64({"alg": "HS256", "typ": "JWT"}), b64({"role": "service_role", "iss": "supabase-demo"}), "s" * 43])
        d = self.repo({"a.sql": f"select '{demo}'", **{f"src/{i}.ts": "await client.responses.create({ m })" for i in range(4)}})
        self.assertEqual([f["level"] for f in self.found(d) if f["check"] == "bundle"], ["low"])
        self.assertEqual(self.scan(d).stdout.count("AI call with no timeout"), 1); self.assertIn("Also in 3 more place(s)", self.scan(d).stdout)

    def test_changes_nothing_and_exit_codes(self):
        d = self.repo(LEAKY); before = sorted((str(p), p.stat().st_mtime_ns) for p in d.rglob("*") if ".git/" not in str(p) and p.is_file())
        self.assertEqual(self.scan(d, "--fail-on", "high").returncode, 1); self.assertEqual(self.scan(self.repo(CLEAN), "--fail-on", "medium").returncode, 0)
        self.assertEqual(before, sorted((str(p), p.stat().st_mtime_ns) for p in d.rglob("*") if ".git/" not in str(p) and p.is_file()))
        self.assertEqual(self.scan("/no/such/folder").returncode, 2)

    def test_plain_folder_and_test_code(self):
        d = self.repo({"tests/a.ts": f'"{STRIPE}"', "node_modules/x/a.js": f'"{STRIPE}"'}, git=False)
        self.assertEqual([(f["file"], f["level"]) for f in self.found(d)], [("tests/a.ts", "low")]); self.assertIn("not a git repo", self.scan(d).stdout)


if __name__ == "__main__":
    unittest.main()
