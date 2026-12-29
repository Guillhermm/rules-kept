#!/usr/bin/env python3
"""Count how often a coding agent kept each of your rules, from logs you already have.

    python3 rules_kept.py sessions [--rules FILE] [--by month|model|agent] [--examples N]
    python3 rules_kept.py history DIR... [--rules FILE] [--since DATE] [--author NAME] [--by month|project]

Everything is read locally and nothing is sent anywhere.
"""
import argparse
import collections
import json
import os
import re
import shlex
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
SESSIONS = Path.home() / ".claude" / "projects"
PLACES = ("chat", "command", "file", "commit")
CHECKS = ("forbid", "require", "max")
HEREDOC = re.compile(r"<<-?[ \t]*(['\"]?)(\w+)\1([^\n]*)\n(.*?)\n[ \t]*\2(?=\s|\)|$)", re.S)
TARGET = re.compile(r">>?[ \t]*(['\"]?)([^\s'\"<>|;&]+)\1")
VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree"}


class RuleError(ValueError):
    pass


def load_rules(path):
    rules = json.loads(Path(path).read_text())
    names = set()
    for rule in rules:
        name = rule.get("name")
        if not name or name in names:
            raise RuleError(f"every rule needs its own name: {rule}")
        names.add(name)
        if rule.get("in") not in PLACES:
            raise RuleError(f"{name}: 'in' must be one of {', '.join(PLACES)}")
        if sum(check in rule for check in CHECKS) != 1:
            raise RuleError(f"{name}: use exactly one of {', '.join(CHECKS)}")
        for key in ("when", "forbid", "require"):
            if key in rule:
                try:
                    re.compile(rule[key])
                except re.error as error:
                    raise RuleError(f"{name}: bad pattern in '{key}': {error}") from None
    return rules


def prose(text):
    """Chat text without code, quotes and block quotes, where a pattern is mentioned rather than used."""
    text = re.sub(r"```.*?(```|$)", " ", text, flags=re.S)
    text = re.sub(r"`[^`\n]*`", " ", text)
    text = re.sub(r"^>.*$", " ", text, flags=re.M)
    return re.sub(r'["“][^"”\n]{0,400}["”]', " ", text)


def invocations(command):
    """The programs a shell command runs, as token lists. Quoted text and heredoc bodies are not programs."""
    lexer = shlex.shlex(HEREDOC.sub(r"\3\n", command), posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace, lexer.commenters, lexer.whitespace_split = " \t\r", "", True
    calls, current = [], []
    try:
        for token in lexer:
            if token and set(token) <= set(";&|()\n"):
                calls.append(current)
                current = []
            else:
                current.append(token)
    except ValueError:
        pass
    calls.append(current)
    return [call for call in map(strip_prefix, calls) if call]


def strip_prefix(call):
    call = list(call)
    while call and re.match(r"^\w+=", call[0]):
        call.pop(0)
    if call[:1] == ["git"]:
        rest = call[1:]
        while rest and rest[0].startswith("-"):
            rest = rest[2 if rest[0] in VALUE_OPTIONS else 1:]
        call = ["git", *rest]
    return call


def commit_subject(call):
    """First line of the -m message, or None when it is not written in the command itself."""
    if call[:2] != ["git", "commit"]:
        return None
    for option, value in zip(call[2:], call[3:]):
        if re.fullmatch(r"-[a-zA-Z]*m|--message", option):
            return None if value.startswith("$") else value.strip().split("\n")[0]
    return None


def written_files(name, args):
    if name in ("Write", "Edit"):
        return [(args.get("file_path", ""), args.get("content") or args.get("new_string") or "")]
    command, files = args.get("command") or "", []
    for match in HEREDOC.finditer(command):
        before = command[:match.start()].rsplit("\n", 1)[-1]
        targets = TARGET.findall(match[3]) or TARGET.findall(before)
        if targets:
            files.append((targets[-1][1], match[4]))
    return files


def judge(rule, text):
    """None when the rule did not apply, otherwise whether it was broken."""
    if "when" in rule and not re.search(rule["when"], text, re.M):
        return None
    if "max" in rule:
        return len(text) > rule["max"]
    found = bool(re.search(rule.get("forbid") or rule["require"], text, re.M))
    return found if "forbid" in rule else not found


def applies_to_file(rule, path):
    if any(part in path for part in rule.get("ignore", [])):
        return False
    return "files" not in rule or path.rsplit(".", 1)[-1].lower() in rule["files"]


def block_texts(block):
    """Yield (place, text, path) for everything in one message block that a rule can look at."""
    if block.get("type") == "text":
        text = prose(block["text"])
        if text.strip():
            yield "chat", text, ""
    elif block.get("type") == "tool_use":
        args = block.get("input") or {}
        if block["name"] == "Bash":
            for call in invocations(args.get("command") or ""):
                yield "command", " ".join(call), ""
                subject = commit_subject(call)
                if subject:
                    yield "commit", subject, ""
        if block["name"] in ("Bash", "Write", "Edit"):
            for path, text in written_files(block["name"], args):
                yield "file", text, path


def read_session(job):
    path, rules = job
    found, stopped = [], set()
    for line in open(path, errors="ignore"):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        message = row.get("message") if isinstance(row, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, list):
            continue
        for number, block in enumerate(content):
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_result" and "hook error" in json.dumps(block.get("content"))[:400]:
                stopped.add(block.get("tool_use_id"))
            if row.get("type") != "assistant" or message.get("model") == "<synthetic>":
                continue
            key = block.get("id") or f"{row.get('uuid')}:{number}"
            tags = {"month": row.get("timestamp", "")[:7], "model": message.get("model", "unknown"),
                    "agent": "subagent" if row.get("isSidechain") else "main"}
            for index, (place, text, file) in enumerate(block_texts(block)):
                for rule in rules:
                    if rule["in"] != place or (place == "file" and not applies_to_file(rule, file)):
                        continue
                    broken = judge(rule, text)
                    if broken is not None:
                        found.append({"key": (key, index, rule["name"]), "rule": rule["name"], "broken": broken,
                                      "call": block.get("id"), "text": evidence(rule, text, file), **tags})
    for item in found:
        item["stopped"] = item["call"] in stopped
    return found


def evidence(rule, text, file=""):
    match = re.search(rule["forbid"], text, re.M) if "forbid" in rule else None
    start = max(0, match.start() - 40) if match else 0
    return " ".join(f"{file} {text[start:start + 120]}".split())


def read_sessions(folder, rules):
    paths = sorted(Path(folder).rglob("*.jsonl"), key=lambda p: p.stat().st_size, reverse=True)
    unique = {}
    with Pool(max(1, (os.cpu_count() or 2) // 2)) as pool:
        for found in pool.imap_unordered(read_session, [(str(p), rules) for p in paths]):
            for item in found:
                unique.setdefault(item["key"], item)
    return list(unique.values())


def find_repositories(folders):
    skip = {"node_modules", ".venv", "venv", ".git"}
    for folder in folders:
        for root, dirs, files in os.walk(folder):
            if ".git" in dirs or ".git" in files:
                yield root
            dirs[:] = [d for d in dirs if d not in skip]


def project_name(repo, base):
    """Path of the main repository, so that every worktree counts as the project it belongs to."""
    command = ["git", "-C", repo, "rev-parse", "--path-format=absolute", "--git-common-dir"]
    common = subprocess.run(command, capture_output=True, text=True).stdout.strip()
    return os.path.relpath(os.path.dirname(common) if common else repo, os.path.realpath(base))


def read_history(folders, rules, since=None, author=None):
    rules = [rule for rule in rules if rule["in"] == "commit"]
    unique = {}
    for repo in find_repositories(folders):
        command = ["git", "-C", repo, "log", "--no-merges", "--format=%aI%x09%s", *([f"--author={author}", "--regexp-ignore-case", "--extended-regexp"] if author else [])]
        log = subprocess.run(command, capture_output=True, text=True, errors="ignore").stdout
        project = project_name(repo, folders[0])
        for line in log.splitlines():
            date, _, subject = line.partition("\t")
            if since and date[:10] < since:
                continue
            for rule in rules:
                broken = judge(rule, subject)
                if broken is not None:
                    # A rebase or a second worktree repeats a commit under a new hash.
                    unique.setdefault((date, subject, rule["name"]), {
                        "rule": rule["name"], "broken": broken, "stopped": False, "month": date[:7],
                        "project": project, "text": subject})
    return list(unique.values())


def summarize(items, by=None):
    groups = collections.defaultdict(lambda: {"chances": 0, "broken": 0, "stopped": 0})
    for item in items:
        row = groups[(item["rule"], item[by] if by else "all")]
        row["chances"] += 1
        row["broken"] += item["broken"]
        row["stopped"] += item["broken"] and item["stopped"]
    return [{"rule": rule, "group": group, **row} for (rule, group), row in sorted(groups.items())]


def table(rows, by):
    lines = [f"{'rule':<32}{by or '':<20}{'chances':>8}{'broken':>8}{'rate':>8}  stopped by a hook"]
    for r in rows:
        rate = f"{100 * r['broken'] / r['chances']:.1f}%"
        group = r["group"] if by else ""
        lines.append(f"{r['rule'][:31]:<32}{group[-19:]:<20}{r['chances']:>8}{r['broken']:>8}{rate:>8}  {r['stopped'] or ''}".rstrip())
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Count how often a coding agent kept each of your rules.")
    sub = parser.add_subparsers(dest="source", required=True)
    sessions = sub.add_parser("sessions", help="read recorded Claude Code sessions")
    sessions.add_argument("--folder", default=SESSIONS)
    sessions.add_argument("--by", choices=("month", "model", "agent"))
    history = sub.add_parser("history", help="read the git history of every repository under a folder")
    history.add_argument("folders", nargs="+")
    history.add_argument("--since", help="first day to count, as YYYY-MM-DD")
    history.add_argument("--author", help="only commits by this author, as an extended regular expression")
    history.add_argument("--by", choices=("month", "project"))
    for command in (sessions, history):
        command.add_argument("--rules", default=HERE / "rules.example.json")
        command.add_argument("--examples", type=int, default=0, help="also print this many broken cases per rule")
        command.add_argument("--json", action="store_true", help="print counts as JSON")
    args = parser.parse_args(argv)
    try:
        rules = load_rules(args.rules)
    except (OSError, ValueError) as error:
        sys.exit(f"cannot use {args.rules}: {error}")
    items = read_sessions(args.folder, rules) if args.source == "sessions" else read_history(args.folders, rules, args.since, args.author)
    if not items:
        sys.exit("nothing to count: no session or commit matched these rules")
    rows = summarize(items, args.by)
    print(json.dumps(rows, indent=1) if args.json else table(rows, args.by))
    for rule in rules if args.examples else []:
        for item in [i for i in items if i["rule"] == rule["name"] and i["broken"]][:args.examples]:
            print(f"  {rule['name']}: {item['text']}")


if __name__ == "__main__":
    main()
