# {{Plan title: the thing being built or changed}}

**Status:** draft <!-- draft → design approved → ready. After that, progress is tracked in the Phases table. -->
**Written:** {{YYYY-MM-DD}}
**Source:** {{link to an existing design doc or spec, if there is one. Delete this line if the design lives only here.}}

## Problem

{{What is wrong or missing today, who it affects, and why it is worth doing now. If a source doc covers this, one sentence and the link is enough.}}

## Goals

- {{An outcome that will be true when this is done, stated so someone could check it.}}

## Non-goals

- {{Something a reader might expect this to cover that it deliberately does not.}}

## Design

{{How it will work, in prose: the parts, what each is responsible for, and how they talk to each other. Write what is specific to this change. If a source doc covers the design, write only what it lacks.}}

```mermaid
{{At least one diagram of the proposed structure or flow: components, data flow or a sequence. Add further diagrams only where one explains something the prose can't.}}
```

## Decisions

| Decision | Chosen | Rejected, and why | Decided by |
| --- | --- | --- | --- |
| {{The question that had more than one reasonable answer}} | {{What we're doing}} | {{Each alternative considered and the reason it lost}} | {{User, or Claude's call}} |

## Phases

| # | Phase | Goal | Exit check | Status |
| --- | --- | --- | --- | --- |
| 1 | [{{name}}](phase-1-{{name}}.md) | {{What is true once this phase is done}} | {{One line: what must pass. If something is expected to fail, say what and which phase fixes it.}} | not started |

<!-- Status is one of: not started, in progress, done. -->

## Working this plan

This directory is the whole plan. This README is the design and the index; each `phase-N-<name>.md` holds the tasks for one phase.

- **One phase per fresh session.** Read this README and the phase doc, then do that phase and nothing beyond it. The session orchestrates subagents however suits the work; tasks are listed in order, and one subagent may take several.
- **Tasks say what to build, not how to type it.** The code is yours to write. An interface given in a task is a contract other tasks rely on, so keep to it or record a deviation.
- **Check cheaply as you go, fully at the end.** Each task has its own "done when". Run the phase's full exit check once, when all its tasks are done.
- **Keep the plan true.** Tick each task when it is done. Set the phase's status in the table above when you start and when you finish. If what you built differs from what the plan said, add a line under Deviations in the phase doc. If that difference invalidates a later phase, amend that phase doc and note it.
- **Finish with one commit** once the exit check passes, covering the code and the updated plan files.