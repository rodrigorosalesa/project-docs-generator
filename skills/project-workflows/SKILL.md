---
name: project-workflows
description: Draw process workflows (draw.io + PNG) with the pworkflow CLI - swimlanes for who does the work, steps left to right, decisions with Yes/No branches, loops, in the brand's colours with AWS icons. Use when the user wants to show HOW work gets done or what happens step by step, especially for business or non-technical readers ("draw the email delivery workflow", "how does an incident get handled", "show the release / approval / onboarding process", "workflow for the business"). For how systems are built and connected use project-diagrams instead. Never hand-write draw.io XML, SVG or Mermaid for these.
---

# Workflows (pworkflow)

A workflow shows **who does what, in what order, and where it branches**. One YAML file per
process in `project-docs/workflows/<name>.yaml`; `pworkflow build` draws `<name>.drawio` and
`<name>.png` next to it. The file says only WHAT happens: positions, sizes, colours and fonts
are fixed by the tool and the brand, so every workflow looks the same.

Workflow vs architecture diagram:
- **Architecture** (project-diagrams): what the system is made of and how data moves. For engineers.
- **Workflow** (this skill): the steps people and systems go through. For the business, support, on-call.

## Commands

```
pworkflow new <name> [--title "..."]   # create project-docs/workflows/<name>.yaml from the template
pworkflow list                         # the project's workflows, and whether they are drawn
pworkflow check [name]                 # exit 0 ok, 1 errors, 2 warnings (no name: all workflows)
pworkflow build [name] [--open]        # draw it (no name: all workflows)
pworkflow sample --open                # reference workflow showing every shape
pworkflow icons                        # PNG sheet of every icon name; read it before choosing icons
```

Run them from the project folder. Names are lowercase with dashes, named after the process:
`email-delivery`, `incident`, `release`, `onboarding` (never just `workflow`).

## The file

```yaml
title: Email delivery
summary: What happens when an internal app sends an email, and who steps in when it fails.
source: 2026-12-10-support-handover          # optional: note, runbook, meeting

lanes:                                        # rows, top to bottom: 2-5, at most 6
  - {id: app, name: Your app, icon: client}
  - {id: notify, name: Notify service, icon: server}
  - {id: support, name: Support team, icon: users}

steps:                                        # in order
  - {id: ask, lane: app, type: start, text: "App asks to send an email"}
  - {id: check, lane: notify, text: "Check the request", after: ask}
  - {id: valid, lane: notify, type: decision, text: "Valid?", after: check}
  - {id: reject, lane: app, type: end, text: "Told what to fix", after: valid, label: "No"}
  - {id: send, lane: notify, icon: ses, text: "Send the email", after: valid, label: "Yes"}
  - {id: sent, lane: notify, type: decision, text: "Delivered?", after: send}
  - {id: arrives, lane: app, type: end, text: "Email arrives", after: sent, label: "Yes"}
  - {id: alert, lane: support, icon: alarm, text: "Alerted after 3 failed tries", after: sent, label: "No"}
  - {id: fix, lane: support, type: wait, text: "Fix the cause", after: alert}
  - {id: resend, lane: support, text: "Resend failed emails", after: fix, next: send}
```

| Field | Meaning |
|---|---|
| `type` | `step` (default), `start`, `end`, `decision` (diamond), `wait` (approval, timer, someone else's work), `document` (report, ticket, note) |
| `after` | the step(s) it comes after; a list where paths join: `after: [fix, deploy]` |
| `label` | text on the arrow from a decision: `Yes` / `No` / `Within 1 hour` |
| `next` | only for loops: jump back to an EARLIER step (dashed arrow along the bottom) |
| `icon` | on lanes and on step / wait / document; names from `pworkflow icons` (see below) |
| `component` | a component id from architecture.yaml: uses its name and AWS icon; checked when renamed |
| `log` | the log item behind the step (D-004); checked against log.yaml |

## Icons

Optional and sparing: on lanes, and on the few steps where a picture helps recognition. Never
on every step.

- **Business** (drawn in the brand's primary colour): `email`, `approve`, `reject`, `clock`,
  `calendar`, `ticket`, `chat`, `form`, `payment`; for lanes `team`, `support`.
- **People and things**: `user`, `users`, `client` (laptop), `mobile`, `server`, `internet`,
  `database`, `documents`, `alarm`, `logs`.
- **AWS services** (in their AWS colours): `sqs`, `ses`, `lambda`, `s3`, `dynamodb`,
  `cloudwatch`... Mainly for technical workflows; a business reader needs "Send the email",
  not the SES logo.

Start, end and decision steps never show icons.

## How to write one

1. **Ask or decide the audience.** Default is the business: plain language, outcomes not
   services ("Email arrives", not "SES SendEmail 200"). Only use service names and AWS icons
   where they help, or when the user asks for a technical workflow (then name it
   `<name>-technical`).
2. **Get the facts** from what the user says, notes in `project-docs/context/notes/`, the runbook,
   the code or the context (`pcontext summary`). Don't invent steps, owners or time limits;
   if something is unknown, ask, or add a question to the log (project-context skill) and leave
   it out of the drawing.
3. **Lanes** are who or what does the work: teams or roles (never personal names), the user's
   app, the service. 2-5 lanes.
4. **Steps**: short verb phrases under ~60 characters. One decision per real choice, each branch
   labelled. Every path ends in an `end` step. 6-15 steps; split bigger processes into two
   workflows.
5. `pworkflow new <name>`, write the file (replace every TODO), `pworkflow check <name>` until
   0 errors; treat warnings (unlabelled branches, steps nothing leads to) as things to fix.
6. `pworkflow build <name>`, then **read the PNG**. Look for arrows crossing boxes or long
   detours: usually fixed by reordering steps, moving a step to another lane or merging steps.
7. Show it where it is needed:
   - **Slides** (project-slides): `- {type: workflow, workflow: <name>}`. Title and caption come
     from the workflow; override with `title:` / `caption:`. `pslides new` adds drawn workflows
     to the status deck by itself.
   - **Word** (project-word): `workflows: [<name>]` in a product plan ("How it works") or
     support runbook ("Troubleshooting"). Only when asked or clearly useful; never added
     automatically.
   Rebuild those decks and documents after changing a workflow.
