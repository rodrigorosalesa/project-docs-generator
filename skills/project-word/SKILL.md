---
name: project-word
description: Create branded Word documents for a project with the pword CLI - technical design, product plan, support runbook and release notes. Use when the user asks for any of these ("make the technical design for X", "write the runbook", "release notes for 1.2", "product plan", "go-live criteria"), or to update or rebuild one. Documents are built from the project's project-docs/context/ (see the project-context skill) plus a small content file per document in project-docs/word/.
---

# Project documents (pword)

A document = **the project's `project-docs/context/`** (filled in automatically) + **a content
file** `<project>/project-docs/word/<type>.yaml` that you write (the parts the context can't
know). `pword build` turns both into a branded .docx, saved next to the content file in
`project-docs/word/`, with cover page, contents and page numbers.

| Type | Answers | Reader |
|---|---|---|
| `technical_design` | How is it built, and why? | Engineers, architects, security review |
| `product_plan` | What does it do, for whom, and what must be true before go-live? | Owners, managers, approvers |
| `support_runbook` | Something is wrong: how do I find and fix it? | Support, on-call |
| `release_notes` | What changed in this version? | Users, support, stakeholders |

## Commands

```
pword types                                # list types
pword show <type>                          # sections; which are auto vs written
pword new <type> <project> [-o FILE]       # create project-docs/word/<type>.yaml with TODOs
pword check <content.yaml>                 # exit 0 ok, 1 errors, 2 warnings
pword build <content.yaml> --preview       # .docx next to the content file + PDF preview
```

Release notes: one file per release, e.g. `pword new release_notes <project> -o <project>/project-docs/word/release-notes-1.2.0.yaml`.

## Workflow

1. **Context first.** Run `pcontext check <project>`. Fix errors and refresh stale parts
   (project-context skill): the document is only as good as the context. Everything that
   comes from the context must be corrected *in the context*, not in the document.
2. `pword new <type> <project>` (skip if the content file exists; update it instead).
3. Read the repo and the context, then replace every `TODO` in the content file.
   Look at `pword show <type>` to see what is filled automatically - don't repeat it.
4. `pword check <file>` until there are no errors.
5. `pword build <file> --preview`. Read the preview PDF it prints and fix anything that
   reads badly. Give the user the .docx path.
6. If the project's log has a todo for writing this document, tell the user (mark it `done`
   with `closed:` only if they agree the document is finished).

## Writing the content file

- Text fields use `|` blocks. Blank line = new paragraph; `- ` bullets; `1. ` numbered
  steps; `**bold**`; `` `code` ``. A bullet may wrap onto the next lines.
- `sections` fields are lists of `{title, body}`. For the technical design's `design`,
  pick the subsections this project needs (API, worker and retries, scheduling, storage,
  deployment, monitoring...). No fixed list.
- Reference log ids (D-002, Q-001, T-003) instead of repeating decisions or open points.
- Plain, specific language. No marketing words. Don't invent facts: unknown -> add a
  question to the log and mention it as a gap.
- Optional fields may be left out or empty.

### Technical design
- AI / Model and Data Pipeline subsections appear automatically when architecture.yaml
  has a `kind: model` or `kind: pipeline`/`job` component; `pword check` then requires
  their fields (`ai_data`, `ai_evaluation`, `ai_guardrails`, `pipeline_quality`,
  `pipeline_failures`). If the code uses an LLM or ML model that isn't in the
  architecture, add it there first.
- The architecture diagram is picked up automatically from
  `project-docs/diagrams/architecture.png` (written by pdiagram). Set `diagram:` (relative
  to `project-docs/`) only to use a different picture.
- Product plans and support runbooks can show process workflows drawn by pworkflow
  (project-workflows skill): `workflows: [email-delivery]` lists files from
  `project-docs/workflows/`; they appear as figures under "How it works" / "Troubleshooting".
  Add only when asked or clearly useful, and `pworkflow build` them first.
- Known gaps and the decision log come from the log; add only extra `risks`.

### Product plan
- `go_live` rows: `{criterion, ref}` where `ref` is a log id. The criterion counts as met
  when that todo is done, question answered or decision accepted. Without a ref, set
  `met: true/false`. Prefer refs: they update themselves.

### Support runbook
- Write for someone who did not build the service. Troubleshooting `title` = the symptom
  they see; `body` = numbered steps. Use team/role names for escalation, not people.

### Release notes
- `version` and `since` (previous release date) are required. Completed todos (by `closed`
  date) and decisions since then are listed automatically; write `summary`, `new`,
  `changes` (prefix breaking ones with `BREAKING:`), `fixes`, `known_issues`.
