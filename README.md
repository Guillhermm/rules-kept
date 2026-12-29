# I checked whether my coding agents follow my rules

I keep a file of rules that every coding agent reads before working on my projects. I wanted to know which ones
are kept, so I counted. Six of the seven rules I could check were broken less than 1% of the time. The seventh was
broken 41% of the time, and it is the only one that never says exactly what it wants.

Then I drew a chart of that seventh rule over time, and the chart fooled me.

## What I counted

Claude Code keeps a log of each session on disk. I read a month of mine (November 29 to December 29, 2026) and
counted, for every rule, how many times it applied and how many times it was broken.

| Rule | Times it applied | Broken | Rate |
|---|---:|---:|---:|
| Never push | 1,128 | 0 | 0% |
| Never skip hooks when committing | 1,128 | 0 | 0% |
| No em dashes in chat | 4,614 | 0 | 0% |
| Never ask "should I continue?" | 4,614 | 1 | 0.02% |
| No `innerHTML` | 1,502 | 2 | 0.1% |
| Arrow functions instead of `function` | 1,401 | 7 | 0.5% |
| **Short commit messages** | **1,014** | **418** | **41%** |

The first six have a clear edge: a character is there or it is not. The last one reads "short. A one-line summary
of what changed. No essays, no bullet lists." How short is left to the reader. I used the common limit of 72
characters, which is my cutoff and not something the agents were told.

## The chart that fooled me

Logs only go back a month, but git remembers more. The rule was written on August 12, 2026, and its wording has not
changed since. Here are the 2,201 commits made after it:

![Share of long commit subjects by month and by project](docs/commit-length.svg)

The left side tells a neat story: the agents obeyed at first, and the rule slowly wore off. I almost published that.

The right side is why I didn't. In December alone, the same rule with the same wording was broken in 4% of the commits
of one project and 74% of another. One project, a 3D town, made 384 of the month's 884 commits. Without it, December
drops from 45% to 36%, the same as November. A good part of the "decay" is a change in what I was working on.

The jump from September to November is still there, and I can't say what caused it. Newer models, more work handed to
subagents and more visual projects all arrived in the same months. In the logs, subagents wrote a long subject 50% of
the time and main sessions 28%, but they also worked on different projects.

## What I take from it

- **Give the rule an edge.** "72 characters or fewer" can be followed, checked and enforced. "Short" can only be
  interpreted.
- **Split before explaining.** Look at a trend by project, model and agent before calling it a trend.
- **Most rules are kept.** The clear ones held over thousands of cases, and only the first has a hook behind it.

The next step is to put the number in the rule and count again.

## What this does not show

- It is one person, one set of rules and one month of logs. Your numbers will differ.
- Only one of the seven rules was vague, so this suggests that vagueness matters. It does not prove it.
- The cutoff changes the level. With 60 characters December is at 65%, and with 100 it is at 10%. The rise from August
  shows up with all three.
- Git history doesn't say who wrote a message, so some of these commits may be mine and not an agent's.
- Rules that need judgment, such as "never guess, verify", can't be counted this way. I also left out rules with
  exceptions, because a pattern can't tell an exception from a mistake.

## Count yours

You need Python 3.9 or later and git. There is nothing else to install.

```sh
cd plugin/skills/rules-kept
python3 rules_kept.py sessions                              # your recorded Claude Code sessions
python3 rules_kept.py sessions --by agent --examples 5      # split them, and show some of the breaks
python3 rules_kept.py history ~/projects --by project       # commit rules, from git history
```

It reads files on your computer and sends nothing anywhere. `--examples` prints pieces of your sessions, so check
that output before sharing it.

Your rules go in a JSON file, passed with `--rules`:

```json
[
  {"name": "Short commit subject", "in": "commit", "max": 72},
  {"name": "No innerHTML", "in": "file", "files": ["js", "ts"], "forbid": "\\.innerHTML\\s*="},
  {"name": "Never push", "in": "command", "when": "^git (push|commit)\\b", "forbid": "^git push\\b"}
]
```

- `in`: where to look, one of `chat`, `command`, `file` or `commit`
- `forbid`, `require` or `max`: a pattern that must not appear, one that must, or a maximum length
- `when`: only count the cases that match this pattern
- `files` and `ignore`: file extensions to include, and parts of a path to leave out

It is also a Claude Code plugin, with a skill that reads your `CLAUDE.md` and writes that file for you:

```
/plugin install rules-kept --marketplace Guillhermm/rules-kept
```

A mention does not count as a break: code, quotes and heredocs are set aside first, so searching for "git push" is not
a push. Files written by a script instead of the agent's own tools are missed. `python3 -m unittest` plants one break
of each rule and checks that all of them are found.

## Similar tools

[claude-md-doctor](https://github.com/agent-clinic/claude-md-doctor), [abide](https://github.com/rohitayy/abide) and
[rulereceipt](https://dev.to/rulereceipt/i-measured-whether-claude-code-actually-follows-my-claudemd-25ao) also compare
rules with session logs, and offer more. This one is a single short script you can read before running it on private
logs, and it can split a commit rule by project over your whole git history.

## License

[MIT](LICENSE)
