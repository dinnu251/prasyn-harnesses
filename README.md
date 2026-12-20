# prasyn-harnesses

Three free plugins for Claude Code, by [Dinesh Godaba](https://askaieveryday.com). They share one idea: "done" should mean somebody checked.

| Plugin | What it does | Start with |
|---|---|---|
| [gloop](gloop) | Holds a session to a goal. Claude can't finish until a separate reviewer approves, and changing a file afterwards cancels the approval. | `/gloop:start <goal>` |
| [leak-check](leak-check) | Reads an AI-built web app for exposed keys, open tables, token leaks, prompt injection and missing limits. Changes nothing. | `/leak-check:run` |
| [proof-setup](proof-setup) | Checks a repo's Claude Code set-up against ten steps, proposes what's missing and tests it. | `/proof-setup:run` |

## Install

```
/plugin marketplace add dinnu251/prasyn-harnesses
/plugin install gloop@prasyn-harnesses
/plugin install leak-check@prasyn-harnesses
/plugin install proof-setup@prasyn-harnesses
```

You need Python 3.7 or later, with no extra packages, and Git Bash on Windows. The plugins make no network requests of their own.

## Run the tests

```
python3 -m unittest discover -s gloop/tests
python3 -m unittest discover -s leak-check/tests
python3 -m unittest discover -s proof-setup/tests
```

## Found something wrong?

Open an issue with the command you ran and what it printed. Remove keys and private code first.

Want your app checked by a person? See the [read-only check-up](https://askaieveryday.com/app-security-audit/).
