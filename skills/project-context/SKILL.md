---
name: project-context
description: Keep a project's project-docs/context/ folder (project.yaml, architecture.yaml, log.yaml, notes/) current with the pcontext CLI. Use at the start of a session, when the user says "process the meeting", "process new notes", shares meeting notes, an email or a chat, says "refresh the context", "what's the state", when a decision is made or a question comes up, and whenever a code change adds, removes or rewires a component. This context is the input for pword, pslides, pdiagram and pworkflow.
---

# Project context

Everything about a project that isn't code lives in one folder in its repo,
`project-docs/`. The `context/` inside it describes the project; the other tools
(documents, diagrams, slides) are generated from it, so it must stay true. You do
the writing; `pcontext` displays and validates.

```
<repo>/project-docs/
  context/
    project.yaml       what it is (summary) and where it stands now (state)
    architecture.yaml  components, datasets and flows (the system model)
    log.yaml           decisions, questions and todos in one dated list
    notes/             raw inputs (meeting notes, emails, chats), YYYY-MM-DD-short-title.md
  word/                Word documents (project-word skill)
  diagrams/            architecture diagrams (project-diagrams skill)
  workflows/           process workflows, one .yaml per process (project-workflows skill)
  slides/              decks (project-slides skill)
  <Project>-Log.xlsx   latest `pcontext export` (a snapshot; re-export to refresh)
```

Don't put anything for these tools elsewhere in the repo.

## Which project?

The user often works from a parent folder that holds many repos (e.g. `Documents\Repos`),
not from inside one repo. Each project is a subfolder with its own `project-docs/`.

- Work out which project the user means from their words ("the notify service" ->
  `notify-service`). If unclear, list subfolders that have
  `project-docs/context/project.yaml` and ask.
- **Always pass the project folder** (the repo) to every command
  (`pcontext summary notify-service`); edit files under `<project>/project-docs/context/`.
- `sources:` in project.yaml are relative to the repo (e.g. `app`, `infra`), not to project-docs.
- No `project-docs/` yet ("create the context for X") -> run the **New project** workflow below.

## Commands

`pcontext` is installed for the user (on PATH). `<dir>` is the project folder; it defaults to the current folder.

```
pcontext summary <dir>              # one-screen view; run before working on a project
pcontext summary <dir> --since DATE # every log item since DATE (weekly recap)
pcontext check <dir>                # exit 0 ok, 1 errors, 2 warnings only
pcontext notes <dir>                # which notes are not processed yet
pcontext export <dir> [--xlsx FILE] # Excel of log.yaml to share (To do / Questions / Decisions); default project-docs/<Project>-Log.xlsx, overwritten each time
pcontext init <dir> --project "Name" --owner "Team"   # creates <dir>/project-docs/ with context/, word/, diagrams/, workflows/, slides/
```

## Rules

1. **Before working on a project:** run `pcontext summary <dir>` (unless a hook already showed it) and use it as background.
2. **Edit YAML, keep comments.** Follow the field reference at the top of each file. After any edit run `pcontext check` and fix every error before finishing.
3. **Never delete log items.** Close them: todo -> `done`/`dropped`, question -> `answered` with `answer`, decision -> `superseded` with `superseded_by` pointing to the new decision. When closing a todo or question, add `closed: <today>` (release notes use it). New ids continue the sequence (`D-006` after `D-005`).
4. **Every log item has a `date`** (the day it was raised or decided) and, when it came from a note, `source:` set to the note's file name without `.md`.
5. **State is a snapshot.** `project.yaml: state` says where things stand *now* in 2-5 sentences: what is built, what is in progress, what is blocked and on what, what is next. Rewrite it; never append dated entries.
6. **Architecture follows the code.** When a change adds, removes or rewires a component, datastore, queue, model or integration, update `architecture.yaml` in the same task. Use `status: planned` / `in_progress` for things not built yet. Flows are listed in story order (how a request or a batch moves through the system), and **every flow has a short `id`** (lowercase, e.g. `store_record`); the diagram story refers to flows by id, so never rename an id without updating `diagrams/layout.yaml`. Workflow steps in `workflows/*.yaml` may point at a component (`component: worker`) or a log item (`log: D-004`); when you rename or remove one, update those too (`pcontext check` warns about broken links).
7. **Do not invent.** If something is unknown, add a `question` instead of guessing. Use team or role names, not personal names, unless the user gives them.

## Workflows

### New project ("create the context for X")
1. `pcontext init <dir> --project "<Readable Name>" --owner "<team>"` (ask for the owner if unknown).
2. Read the repo: README, entry points, infrastructure code (CDK/Terraform/CloudFormation),
   pipeline/job definitions, Dockerfiles, config. Fill in:
   - `project.yaml`: `summary`, `state` (what is built, what looks unfinished), `sources`
     (the folders that hold the code and infrastructure).
   - `architecture.yaml`: components, datasets and flows you can see in the code. Mark
     anything only mentioned in TODOs or docs as `planned`.
   - `log.yaml`: only what the repo states (TODO/FIXME items worth tracking as todos;
     open points as questions). Don't invent past decisions.
3. `pcontext check <dir>`, fix errors, then show the user `pcontext summary <dir>` and say
   what you were unsure about.

### "Process new notes" / user pastes a meeting, email or chat
1. If the input is not saved yet, save it verbatim to `project-docs/context/notes/YYYY-MM-DD-short-title.md`
   (date it happened; e.g. `2026-11-25-standup.md`, `2026-11-26-email-from-cyber.md`).
   For "process new notes", `pcontext notes` lists the ones marked NOT PROCESSED.
2. Read it and add to `log.yaml`: each decision, each open question, each agreed todo, all with `source:` = note name.
3. Close items it resolved (answered questions, finished todos, superseded decisions).
4. Update `architecture.yaml` and `state` if it changed them.
5. `pcontext check`, then tell the user in a few lines what you added and changed.

### Quick updates in chat ("Q-001 is answered: 90 days", "the alarm routing is done")
Update `log.yaml` directly (no note, no `source`), then `pcontext check`.

### "Refresh the context" (end of a session or week)
1. `pcontext check` and read its warnings: changed source files, unprocessed notes.
2. Compare `architecture.yaml` with the code under `sources:`; fix differences.
3. Process unprocessed notes.
4. Rewrite `state`, set `last_reviewed` to today.
5. `pcontext check` must show no errors.

### During normal coding
- A decision was made (by the user or agreed in chat) -> add a `decision` with `why`.
- Something is unclear and blocks or shapes the design -> add a `question`.
- Work is left for later -> add a `todo`. Mark todos `done` when you finish them.

### "Share the todos / questions / decisions" (Excel for others)
1. Run `pcontext check` first; fix errors so the export is correct.
2. If `state` is out of date, refresh it (it is printed at the top of the To do tab).
3. `pcontext export` and give the user the path. Remind them it is a read-only snapshot:
   answers or updates people send back go into `log.yaml` (via notes or chat), not the Excel.
