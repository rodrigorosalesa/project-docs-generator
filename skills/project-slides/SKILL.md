---
name: project-slides
description: Build branded PowerPoint decks with the pslides CLI - status updates, architecture walkthroughs, sprint check-ins, stakeholder briefings. Use whenever the user asks for slides, a deck, a presentation or a status update in PowerPoint ("make the status deck for X", "slides for the steering committee", "add a timeline slide"). Decks are YAML files in the project's project-docs/slides/ and can fill slides from the project context (see the project-context skill). Never build a .pptx by hand or with python-pptx directly.
---

# Project slides (pslides)

A deck is a YAML file in `<project>/project-docs/slides/`. `pslides build` turns it into a
branded `.pptx` next to it. You choose *what* each slide says; the tool owns how it looks
(template, colours, fonts, footer, slide numbers), all from the
`brand/` folder of project-docs-generator. Never pick colours or fonts yourself.

## Commands

```
pslides types                          # every slide type, its fields, and the context sources
pslides new <project> [-o FILE]        # status deck that fills itself from the context
pslides check <deck.yaml>              # exit 0 ok, 1 errors, 2 warnings
pslides build <deck.yaml> --preview    # .pptx next to the deck + PNGs via PowerPoint
```

## Slide types

| Type | Use for | Key fields |
|---|---|---|
| `title` | Cover | title, subtitle, date; `cover: alt` for the template's other cover style |
| `agenda` | Running order | items (1-9) |
| `section` | Divider between parts | number, title, subtitle |
| `statement` | One big takeaway (`**bold**` uses the brand's primary colour) | statement (< 160 chars), subtext |
| `cards` | Workstreams / components with status | cards: {title, status, headline, items} (2-6) |
| `stats` | Headline numbers | stats: {value, label, items} (2-4), note |
| `table` | Structured rows | headers, rows, status_column, widths (rows <= 12) |
| `process` | 3-6 steps / stages as chevrons | steps: {title, text} (3-6) |
| `flow` | How it works: numbered walk-through | steps: {title, text} (1-12, two columns above 6) |
| `milestone` | Timeline with swimlanes | lanes: {name, items: {label, start, end, status}}, today |
| `status` | Done / in progress / next / blocked | summary, columns: {heading, status, items, numbered} (2-4) |
| `showcase` | Screenshot, code or diagram + points | image (path relative to the deck), caption, points |
| `workflow` | A pworkflow drawing, full width (project-workflows skill) | workflow (name in project-docs/workflows/), title, caption (default: the workflow's title and summary) |
| `closing` | End slide | title (default "Thank you"), subtitle |

Status values and colours: `done` green, `in_progress` blue, `planned` grey,
`open` / `waiting` / `at_risk` amber, `blocked` red (`built`, `accepted`, `answered` show green).
Text fields accept `**bold**`, `` `code` ``, `- bullets` and `1. steps`. Any slide may have `notes:` (speaker notes).

## Filling slides from the context

Add `context: <source>` to a slide; values you write on the slide override what it fills.

| Source | Fills | From |
|---|---|---|
| `project` | title | project name, today's date |
| `state` | statement | first sentence of `state` |
| `stats` | stats | go-live met, open todos, open questions, recent decisions |
| `log` | status | Done (closed since `deck.since`), In progress, Next, Open questions |
| `architecture` | showcase | the full diagram (`diagrams/architecture.png` from pdiagram) as big as the slide allows; the story steps and key decisions go to the speaker notes |
| `flows` | flow | every flow as a numbered "how it works" step (up to 12) |
| `component_table` | table | every component: runs on, what it does, status (`kinds: [...]` to filter) |
| `components` | cards | components as status cards, unfinished first (`kinds: [...]` to filter) |
| `open_questions` / `todos` / `decisions` | table | the log |
| `go_live` | table | the product plan's go-live criteria (`project-docs/word/product_plan.yaml`) |

## Workflow

1. **Context first**: `pcontext check <project>`; refresh it if stale (project-context
   skill). A status deck is only as current as the context.
2. **Status deck**: `pslides new <project>` gives a ready deck: title, at a glance, where we
   are, then architecture (diagram slide once `diagrams/architecture.png` exists, how it
   works, components in detail), one `workflow` slide per drawn workflow in
   `project-docs/workflows/` (undrawn ones as commented lines), then go-live, open questions,
   decisions, closing. Remove workflow slides the audience doesn't need. Set `deck.since` to the
   last update's date. Add a `milestone` slide by hand when dates are known.
   **Other decks** (architecture walkthrough, steering committee...): write the YAML
   yourself in `project-docs/slides/<name>.yaml`; mix written slides and `context:` slides.
3. `pslides check` until there are no errors. Treat warnings (too many items, long
   statement) as "split or shorten this slide".
4. `pslides build <deck> --preview` and **look at every PNG**. Fix overflowing text by
   shortening it or splitting the slide, not by cramming.
5. Give the user the .pptx path.

## Writing good slides

- One message per slide; the title says it ("Go-live blocked on SES", not "Status").
- Fewer, shorter bullets: 3-5 per card or column, under ~12 words each.
- Reference log ids (D-002, T-001) instead of retelling decisions.
- Architecture: `{type: showcase, title: Architecture, context: architecture}` shows the
  pdiagram picture as big as the slide allows and writes the walkthrough into the speaker
  notes. Adding `points:` puts text on the slide and shrinks the picture, so prefer `notes:`.
- A `showcase` without `points` always fills the slide with its image.
- Don't invent dates or numbers: missing facts become a question in the context log.
