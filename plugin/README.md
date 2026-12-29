# rules-kept

Counts how often your coding agent kept each rule in `CLAUDE.md`, using the Claude Code sessions and git commits
already on your computer.

Ask Claude something like "are my rules being followed?". The skill reads your instruction files, separates the rules a
pattern or a length can check from those that need judgment, runs the counter, and reports how many chances each rule
had and how often it was broken. It can split the result by month, project, model or agent.

Install it in Claude Code:

```
/plugin install rules-kept --marketplace Guillhermm/rules-kept
```

It needs Python 3.9 or later and git. The script has no dependencies, makes no network requests and changes nothing in
your projects. Session logs are private, so read the examples it prints before you share them.

The source, the tests and a month of real results are at
[Guillhermm/rules-kept](https://github.com/Guillhermm/rules-kept).
