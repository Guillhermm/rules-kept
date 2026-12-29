---
name: rules-kept
description: Count how often the agent kept each rule in CLAUDE.md, from recorded Claude Code sessions and git history. Use when someone asks whether their rules are being followed, which rules are ignored, or to audit CLAUDE.md or AGENTS.md against what really happened.
---

# Rules kept

`rules_kept.py`, in this skill's folder, does the counting. It needs Python 3.9 or later and git.

1. Read the instruction files that apply (`~/.claude/CLAUDE.md`, the project's `CLAUDE.md` or `AGENTS.md`).
2. Split the rules in two: those a pattern or a length can check, and those that need judgment. Only the first
   kind can be counted. List the second kind for the person and say they were not measured.
3. Write the first kind to a `rules.json` outside any repository, in the format of `rules.example.json`. Each
   rule has a `name`, a place (`in`: `chat`, `command`, `file` or `commit`) and exactly one of `forbid`,
   `require` (patterns) or `max` (a length). `when` limits it to the cases where the rule applies.
4. When a rule has no number or clear edge ("short", "small"), choose a cutoff and tell the person it is yours.
5. Run `python3 rules_kept.py sessions --rules rules.json --examples 5`. For commit rules also run
   `python3 rules_kept.py history DIR --rules rules.json --by month` and `--by project`.
6. Read the examples before reporting. If a rule's examples are not real breaks, fix its pattern and run again.
7. Report chances, breaks and rate for each rule. Before explaining a change over time, split it by project,
   model and agent: a change in the mix of work looks the same as a rule wearing off.

Session logs are private. Keep the output on this computer and do not paste examples into anything public.
