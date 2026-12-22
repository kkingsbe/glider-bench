# Phase {{N}}: {{name}}

Part of [{{plan title}}](README.md). Read that first.

**Goal:** {{What is true once this phase is done, in one or two sentences.}}

**Starts from:** {{What this phase assumes is already in place: an earlier phase, or the codebase as it stands. Name anything specific it builds on.}}

## Tasks

In order. How they are split between subagents is up to the session doing the phase.

### 1. {{The outcome, as a short title}}

- [ ] Done

{{What is true when this task is done, and why it is needed, in a few sentences. Describe behavior, not activity.}}

- **Files:** {{Each file created or changed, by path, with create/modify.}}
- **Interfaces:** {{Any signature, schema, event or contract another task or phase depends on. The shape only: a type, a function signature, a table definition. Never a function body. Delete this line if there is none.}}
- **Tests:** {{The behaviors that need coverage, named in words. Delete this line if the task changes no behavior.}}
- **Done when:** {{A cheap check for this task alone: a specific test file passing, a command's output, something visible in the app.}}

### 2. {{Next task}}

- [ ] Done

{{...}}

## Exit check

Run once, when every task above is done.

```bash
{{The full commands: test suite, type-check, lint, build. Use the repo's real commands.}}
```

{{Anything to verify by hand, as specific steps and the expected result. Delete if there is none.}}

{{If anything is expected to fail at the end of this phase, say exactly what and which later phase fixes it. Delete if the exit is fully green.}}

When it passes: set this phase to `done` in the README's table and make one commit with the code and the updated plan files.

## Deviations

Nothing recorded. <!-- The executing session replaces this with one line per difference between what was planned and what was built, and why. -->