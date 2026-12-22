---
name: planning
description: Write a durable plan for software work as a directory under docs/plans/ - a design doc (README.md) plus one implementation doc per phase, each phase sized for a fresh session to carry out. Use when the user asks to plan something, write a plan, a design doc or an implementation plan, break work into phases, or turn a brainstorming or grilling session into a plan ("write this up as a plan", "plan this out"). Use it only when a written plan is asked for; a large or multi-step coding request is not by itself a reason to load it. It writes the plan and stops; it does not implement.
---

# Planning

This skill turns an understood piece of software work into a plan that lives in the repo: one design doc and one implementation doc per phase. It only writes the plan. The building happens later, one phase per fresh session, and those sessions never load this skill, so everything they need has to be in the plan directory.

It exists because of four specific failures:

- **The plan evaporates.** It lived in chat or a hidden plan file, and the next session started from nothing.
- **Design and steps are one blob.** The why and the what can't be reviewed apart from the how and the order.
- **The plan is the implementation.** The planner writes and tests most of the solution, pastes it into the plan, and the executor does it all again.
- **The detail is wrong.** Steps too vague to act on, or padding nobody asked for, or every task scripted as write-test, run, implement, run, commit.

Each rule below counters one of these. Keep that in mind when a case isn't covered.

## What gets created

```
docs/plans/YYYY-MM-DD-<slug>/
  README.md              # the design, the decisions, the phase index, how to work the plan
  phase-1-<name>.md      # tasks and exit check for phase 1
  phase-2-<name>.md
  ...
```

It is always a directory, even for one phase, so every plan has the same shape. The date is the day the plan is written. The slug is short and specific (`invoice-export`, not `improvements`). If the repo's `CLAUDE.md`, `AGENTS.md` or existing plans show a different home for plans, use that instead of `docs/plans/`.

Templates are in `templates/` next to this file. Placeholders are `{{like this}}`, and the brace text says what goes there.

This skill writes files, so it can't run inside built-in plan mode. If the session is in plan mode, say so and ask the user to leave it.

## Procedure

### 1. Take stock of what is already known

The skill is invoked in three situations, and it shouldn't care which:

- after a grilling session, where the decisions are in the conversation;
- after brainstorming, where there may be a written design doc;
- cold, with only a request.

Read the conversation. Look for an existing design doc or spec for this work (in `docs/`, or wherever the conversation points). Work out what is decided, what is assumed, and what is unknown.

### 2. Explore

Read the code the work touches. Run things when running them answers a question: the existing tests, a type-check, a script, a quick experiment to see how a library actually behaves. Establishing facts this way is the job.

What you must not do is build the solution. If you find yourself writing the feature, or most of it, to "make sure the plan works", stop: that work gets thrown away and done again by the executor, which is the single most expensive thing a planning session can do. An experiment answers one question and is small. If something can only be learned by building a real slice, make that slice the first phase.

### 3. Ask only what changes the design

Sort every open point three ways:

- **A fact** (how does the code do X, is there already a Y): look it up. Never ask the user for something a search or a command answers.
- **A minor choice** that a sensible builder could settle without changing what gets built: settle it, and record it in the README's decisions as Claude's call so the user can overrule it at the gate.
- **A decision that changes what gets built** and that only the user can make: ask.

Put all the questions in one round, through the question tool if the session has one, each with your recommended answer. After a thorough grilling or brainstorm there is usually nothing left to ask, and then you ask nothing. Don't manufacture questions to look careful.

### 4. Write the README

Copy `templates/README.md` and fill it. It holds:

- **Problem**: what is wrong or missing, and why it matters now.
- **Goals and non-goals.**
- **Design**: how it will work, in prose, with at least one Mermaid diagram of the proposed structure or flow. Add more diagrams only where one explains something prose can't.
- **Decisions**: each significant decision, what was chosen, what was rejected and why, and who decided (the user, or Claude's call). This is the section a later reader uses to avoid reopening a settled question, so a rejected option without its reason is not worth writing.
- **Phases**: the index, one row per phase, with its goal, its exit check and its status.
- **Working this plan**: the short fixed section that tells an executing session how the directory works. Keep its substance.

Add other sections (interfaces, data model, how the code works today, migration, rollout) only when there is something specific to this work to say in them. An interface or schema belongs in the README when it is itself a design decision; otherwise it lives in the task that introduces it.

**If a design doc already exists**, link it under Source and don't restate it. The README then holds only what the source lacks: usually the decisions, the diagram and the phases. If the design exists only in the conversation, the README is its only written form, so write it in full.

**Cutting phases.** A phase is the work one fresh session completes, acting as an orchestrator that hands tasks to subagents. So a phase can be larger than one context's worth of typing, but it must be one coherent thing to coordinate. Cut along real seams:

- Prefer cuts where the codebase can stop in a working state with the exit check green, so the user can pause after any phase. This usually means slices that each work end to end, not one phase per layer.
- Where a green stop isn't practical, the phase's exit check says exactly what is expected to fail, and names the later phase that fixes it.
- One phase is a fine answer for small work. Never add phases to make a plan look thorough.

**Then stop.** Show the user the README path, the phase list, and the calls you made yourself, and wait for approval. Do not write phase docs for a design that hasn't been approved; a correction to the design would mean rewriting all of them. When they approve, set the README's status to `design approved`.

### 5. Write every phase doc

Copy `templates/phase.md` once per phase. Write them all now, so the user reviews a complete plan before anything is built.

A phase doc is a plain ordered list of tasks, in the order they should be done, followed by one exit check. Do not group tasks into waves or assign them to subagents: the executing session decides how to divide the work, and one subagent may take several tasks.

Each task has:

- **The outcome**: what is true when the task is done, and why, in a few sentences. Name behavior, not activity.
- **Files**: the files it creates or changes, by path.
- **Interfaces**: any signature, schema, event or contract that another task or phase depends on. This is the one place code-like text belongs, and only the shape: a type, a function signature, a table definition. Never a function body.
- **Tests**: the behaviors that need test coverage, named in words ("rejects an expired token", "returns an empty list for a new account"). Not test code, and no prescribed order of writing them.
- **Done when**: a cheap, targeted check for this task alone: one test file passing, a command's output, something visible in the app. Not the full suite.

The level of detail to aim for: an executor who has read the README and this doc could start each task without asking a question, and still has all the actual coding left to do. If a task could be handed to someone as a ticket and they'd know what to build and how to tell it's built, it is detailed enough.

The **exit check** comes once, at the end of the phase: the full commands to run (test suite, type-check, lint, build), anything to verify by hand, and any failure that is expected and which phase removes it. Running the whole suite after every small change is slow and tells the executor little, so the full run happens here and only here.

### 6. Review your own work

Re-read the whole directory against this list and fix what fails:

- Every task names its files and has a "done when" that someone could actually run or observe.
- No task contains a function body or a full implementation.
- No step is vague: nothing like "update the service accordingly", "add error handling" or "wire it up" without saying what, where and how to tell.
- No time estimates, no effort sizing, no phase that exists only as scaffolding.
- No section filled with generic text. A section with nothing specific to say is deleted.
- Every phase has an exit check, and any exit that isn't fully green names what fails and the phase that fixes it.
- The README's phase table matches the phase files: same count, same names, links that resolve.
- Every interface a task relies on is defined in the README or in an earlier task.
- Every decision in the README says who made it, and Claude's calls are marked as such.
- No leftover `{{placeholders}}`.

### 7. Hand over and stop

Tell the user where the plan is, list the phases, and list the calls you made yourself so they can check those first. When they approve the phase docs, set the README's status to `ready`.

Then stop. Do not start phase 1, do not offer to, and do not commit the plan unless the user asks. Starting a phase is the user's move, in a fresh session.

## How the plan is used afterwards

You write for this reader: a fresh session given the README and one phase doc, with no memory of the planning conversation. It orchestrates subagents to do the tasks, runs the exit check once at the end, and commits once when it passes.

The plan is a living record. The executing session ticks tasks off, updates the phase's status in the README, and writes a line under Deviations whenever what it built differs from what the plan said. If a deviation invalidates a later phase, it amends that phase doc and says so. The README's "Working this plan" section tells it all of this, which is why that section must survive your edits.

## Files in this skill

- `templates/README.md`: the top-level doc.
- `templates/phase.md`: one phase doc.