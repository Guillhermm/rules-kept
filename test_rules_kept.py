import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "skills" / "rules-kept"))
import rules_kept as rk

RULES = rk.load_rules(rk.HERE / "rules.example.json")


def text(value):
    return {"type": "text", "text": value}


def bash(command, call="c1"):
    return {"type": "tool_use", "id": call, "name": "Bash", "input": {"command": command}}


def row(block, number=0, kind="assistant", **extra):
    message = {"model": "model-x", "content": [block]}
    return {"type": kind, "uuid": f"u{number}", "timestamp": "2026-12-01T10:00:00Z", "message": message, **extra}


class Sessions(unittest.TestCase):
    def read(self, *rows, copies=1):
        with tempfile.TemporaryDirectory() as folder:
            for copy in range(copies):
                Path(folder, f"{copy}.jsonl").write_text("not json\n" + "\n".join(json.dumps(r) for r in rows))
            return rk.read_sessions(folder, RULES)

    def broken(self, *blocks):
        items = self.read(*(row(b, n) for n, b in enumerate(blocks)))
        return sorted({i["rule"] for i in items if i["broken"]})

    def test_catches_one_planted_break_of_every_rule(self):
        self.assertEqual(self.broken(
            text("A pause — in the middle."),
            text("The first part is done. Should I continue with the rest?"),
            bash("cd app && git -C . push origin main", "a"),
            bash("git commit --no-verify -m ok", "b"),
            bash("cat > src/a.js <<'EOF'\nfunction go(a) {\n  x.innerHTML = a;\n}\nEOF", "c"),
            bash(f"git commit -qm '{'x' * 73}'", "d"),
        ), sorted(rule["name"] for rule in RULES))

    def test_a_mention_is_not_a_break(self):
        self.assertEqual(self.broken(
            text("The rule bans `—` and the phrase \"should I continue?\" in chat."),
            bash("grep -rn 'git push' docs; echo \"git commit --no-verify\"", "a"),
            bash("cat > notes.md <<'EOF'\ngit push\nx.innerHTML = 1\nEOF", "b"),
            bash("cat > /tmp/a.js <<'EOF'\nfunction go() {}\nEOF", "c"),
        ), [])

    def test_a_copied_session_is_counted_once(self):
        items = self.read(row(bash("git commit -m ok")), copies=2)
        self.assertEqual(sum(i["rule"] == "Never push" for i in items), 1)

    def test_marks_what_a_hook_stopped(self):
        result = {"type": "tool_result", "tool_use_id": "c1", "content": "PreToolUse:Bash hook error: no"}
        items = self.read(row(bash("git push")), row(result, 1, "user"))
        self.assertEqual([i["stopped"] for i in items if i["rule"] == "Never push"], [True])

    def test_separates_subagents(self):
        items = self.read(row(text("Hello there"), 0), row(text("Hello again"), 1, isSidechain=True))
        rows = rk.summarize([i for i in items if i["rule"] == "No em dash in chat"], "agent")
        self.assertEqual([(r["group"], r["chances"]) for r in rows], [("main", 1), ("subagent", 1)])


class Commands(unittest.TestCase):
    def test_subject_comes_from_the_message_option(self):
        for command, subject in (
            ("GIT_AUTHOR_DATE=x git commit -qm 'Fix; the && thing'", "Fix; the && thing"),
            ('git -c a=b commit -m "One\n\nTwo"', "One"),
            ("git commit --amend --no-edit", None),
            ('git commit -m "$message"', None),
        ):
            self.assertEqual(rk.commit_subject(rk.invocations(command)[0]), subject, command)

    def test_heredoc_target_before_or_after_the_marker(self):
        for command in ("cat > a.py <<'E'\nx\nE", "cat <<E > a.py\nx\nE"):
            self.assertEqual(rk.written_files("Bash", {"command": command}), [("a.py", "x")])


class History(unittest.TestCase):
    def test_counts_commits_by_project_and_date(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, subject, date in (("one", "Short", "2026-12-01"), ("two", "y" * 80, "2026-12-02"), ("two", "Old", "2026-01-01")):
                repo = Path(folder, name)
                subprocess.run(["git", "init", "-q", repo], check=True)
                env = {**os.environ, "GIT_AUTHOR_DATE": f"{date}T18:00:00", "GIT_COMMITTER_DATE": f"{date}T18:00:00"}
                subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null",
                                "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", subject], env=env, check=True)
            subprocess.run(["git", "-C", Path(folder, "two"), "worktree", "add", "-q", Path(folder, "copy")], check=True, capture_output=True)
            rows = rk.summarize(rk.read_history([folder], RULES, "2026-11-01"), "project")
            strangers = rk.read_history([folder], RULES, author="someone else")
        self.assertEqual([(r["group"], r["chances"], r["broken"]) for r in rows], [("one", 1, 0), ("two", 1, 1)])
        self.assertEqual(strangers, [])


class Rules(unittest.TestCase):
    def test_rejects_rules_it_cannot_check(self):
        for bad in ({"in": "chat", "forbid": "x"}, {"name": "a", "in": "mind", "forbid": "x"}, {"name": "a", "in": "chat"},
                    {"name": "a", "in": "chat", "forbid": "("}, {"name": "a", "in": "commit", "max": 5, "forbid": "x"}):
            with tempfile.NamedTemporaryFile("w", suffix=".json") as file:
                json.dump([bad], file)
                file.flush()
                self.assertRaises(rk.RuleError, rk.load_rules, file.name)


if __name__ == "__main__":
    unittest.main()
