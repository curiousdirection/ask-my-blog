# CLAUDE.md

- this repo is public

## Context

[Ask my blog: AI project plan](https://claude.ai/artifact/Xr4pbFzVK8HgdvsU9yFs3t#abd9f984-4c35)

## What to document

Only document what an agent can't get from its training data, the code, or a quick look at official docs:

- research with no official source, such as undocumented endpoints or a store's terms, with sources and the date checked
- surprises: behaviour that differs from the docs or that they don't cover

Don't document what reading the code makes clear. If the code isn't clear, improve its names or add a short comment next to it rather than writing a doc. Link to sources instead of copying them.

If you document something make it clear so a human can review it.

## Architecture decision records (ADRs)

An ADR in `docs/decisions` records what we knew on its date. After its pull request is merged, do not change it, even if its numbers become old. The only permitted change is a link to a newer ADR. If a decision changes, write a new ADR.

Put a measured number in one ADR only, with its date. Other documents link to it.

For ADRs and other documents: show a short draft in the chat and agree on it before you open or change a pull request. Start each table cell with the main point.

## Test data

Write an article in a test the way it looks in a Markdown file, with one line for each line:

```python
body=dedent("""\
    ## SQLite

    No server.
    """)
```

Do not put the whole article on one line, such as `body="## SQLite\n\nNo server.\n"`.

## Library docs

Library APIs change faster than training data, so check the current docs before using one. 

## When to push

When you have completed work on a worktree or using Claude Code on web push the changes to a branch and create a PR. Fill in the PR template (`.github/pull_request_template.md`); keep each section to a few lines. The person who asked for the change checks it before merging.

When you change a prompt or the default model, ask the user to run the evals before the merge, and give them the command. Ask them to read all the answers too, because the judge misses bad ones. If only the wording of a prompt changes, 3 or 4 questions that show the change are enough. Run the full evals if you change the model or what it may say.
