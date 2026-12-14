---
name: product-brief
description: "Turn a fuzzy request into a one-page brief before anyone builds: one-sentence goal, in and out of scope, observable done criteria, the smallest deliverable pieces, and a handoff line. Use when a request needs shaping, a feature needs scoping, or work must be split for builders and a reviewer."
---

# Product brief

Outcome: a one-page brief that a builder can start from without asking what is
meant, and a reviewer can check line by line.

## When this applies

A request arrives as an idea, a sentence or a wish, and someone is about to
write code, draw a screen or run a test. Shape it first. Skip this skill when the
work is a single known change with an owner and a clear finish.

## Before the first line

Write one sentence: **who wants what, and why**. If that sentence cannot be
written, stop and find the missing part. No task list exists before it.

Then say what this version is **not**. An out-of-scope line without a reason is
a wish to be argued with later.

## The brief in order

1. **Goal** — one sentence, `who wants what, because why`. No solutions in it.
2. **In scope** — 3 to 7 lines, each a thing a user can do or see.
3. **Out of scope** — each line: what, why it waits, and what would bring it
   back. This is what stops scope creep in week three.
4. **Done when** — 3 to 6 checks a reviewer runs: an action and an expected
   result. No adjectives, no "feels right".
5. **Pieces** — the smallest units that can be finished and reviewed in one
   sitting, each with a lane (build, screen, test, analysis) and its
   dependency. A piece that needs two lanes is two pieces.
6. **Assumptions** — anything unanswered, marked as an assumption, with the
   date it was assumed. Ask at most one question; if no answer comes, assume
   and continue.
7. **Decision for the owner** — the open product choices as options, each with
   one line of cost, and one recommendation. The owner decides; never the brief.

Use `references/brief-template.md` as the shape, and
`references/example-brief.md` when the bar is unclear.

## Rules

- **One page.** If it does not fit, the goal is carrying two products.
- **Observable over descriptive.** "The list shows the invoice after a refresh"
  beats "the list is reliable".
- **Extend, do not rebuild.** If a brief already exists for this product,
  revise it and keep its history in git rather than writing a twin.
- **No code, no screen, no test in the brief.** Name the lane and the expected
  result; the building belongs to that lane's owner.
- **Numbers need a source.** A target, a date or a count is either measured or
  marked as an assumption.
- **Never decide product direction alone.** Options plus a recommendation, then
  wait.

## Handoff

Give the brief a path, and hand it over with one status line:
`stage — path to the brief — open gaps`.

When the brief becomes a new repository, fill that flow's `brief.json` from it
instead of retyping: `purpose` is the goal line, `user` is the who,
`done_when` is the first done check, `status` starts as `experiment`, and
`kill_by` is the date the out-of-scope list gets re-read.

## Verify

```bash
node scripts/check-brief.mjs path/to/brief.md
```

`BRIEF OK` means every required section is present, the done checks are specific
enough to run, and there are at least three in-scope lines. Exit `0` is `BRIEF OK`;
exit `1` prints one problem per line or a usage or read error. Anything printed
is a list to fix, not a judgement on the idea.
