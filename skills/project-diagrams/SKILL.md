---
name: project-diagrams
description: Build clean architecture diagrams (draw.io + PNG) with the pdiagram CLI - numbered story panel, coloured zones, AWS/VPC frames, real AWS icons, status by line style. Use whenever the user wants an architecture diagram, solution or hosting view, data-flow or integration drawing ("draw the architecture for X", "update the diagram"). Never hand-write draw.io XML, SVG or Mermaid for these.
---

# Architecture diagrams (pdiagram)

A diagram has two inputs:

- **WHAT is drawn** - boxes, arrows, names, status - comes from the project context,
  `project-docs/context/architecture.yaml` (components, flows). Fix facts there, never in the layout.
- **HOW it is arranged** - zones, columns, frames, the numbered story - lives in
  `project-docs/diagrams/layout.yaml`.

`pdiagram build` writes `project-docs/diagrams/architecture.drawio` and `architecture.png`.
The technical design (pword) and the Architecture slide (pslides) pick up that PNG
automatically; the slide's speaker notes get the story steps and key decisions.

## Commands

```
pdiagram new <project>           # draft layout.yaml from the context (zones by kind, one step per flow)
pdiagram check <project>         # exit 0 ok, 1 errors, 2 warnings
pdiagram build <project> [--open]
pdiagram icons                   # PNG sheet of every icon name; read it before choosing icons
```

## layout.yaml

```yaml
title: "Notify Service - architecture"
subtitle: "How an email request travels from a client app to SES"
columns:                    # left to right; each column = zones stacked top to bottom
  - [callers]
  - [edge]
  - [compute]
  - [data, monitoring]
  - [external]
zones:
  compute: {label: ECS on Fargate, contains: [api, worker]}      # component ids
  monitoring: {label: Monitoring, contains: [dlq_alarm], category: observe}
  data: {label: Data, contains: [table, queue, dlq], columns: 2}   # cards side by side
frames:                     # aws | vpc | region | account | group, drawn around zones
  - {type: aws, label: "AWS account (sandbox)", around: [edge, compute, data, monitoring]}
  - {type: vpc, label: Private VPC, around: [edge, compute]}
story:                      # flows = flow ids from architecture.yaml (never positions)
  - {title: Request, text: "A client app calls POST /emails ...", flows: [request, forward]}
security: ["HTTPS to the load balancer; tasks in private subnets"]
# assumptions: [...]       # leave out to list the log's open questions
```

Everything is placed automatically on a grid (same-size cards, aligned zones, frames sized
around their zones, evenly spaced arrow ports, long arrows routed through the gaps).
There are no coordinates to maintain.

Colour categories (zone `category`, or component `category:` in the context): client, entry,
network, compute, data, storage, integration, observe, security, ai, analytics, devops, external.

## Workflow

1. **Context first**: `pcontext check <project>`. Every box and arrow must exist in
   `architecture.yaml` - add missing components/flows there (project-context skill).
   Don't draw anything you can't point to in the code, IaC or context; put open points
   in the log as questions (they appear in "Assumptions to confirm").
2. No `layout.yaml` yet: `pdiagram new <project>`. Then improve the draft:
   - **Group the story** into 3-7 steps a reader can follow; each step lists its flows
     **by id** (`flows: [request, forward]`). If a flow has no id, add one in architecture.yaml
     first. Step titles are 1-3 words ("Request", "Store and queue"), text is one sentence.
   - **Zones** by where things run or what they are ("ECS on Fargate", "Data and messaging",
     "Monitoring"); 1-4 cards per zone, `columns: 2` for more.
   - **Columns in flow order**, so most arrows go left to right between neighbouring
     columns. Arrows that skip a column are routed over the top; keep them few.
   - **Frames** for the AWS account and the VPC (only zones that really run inside it).
   - Wrong icon? Set `icon:` on the component in architecture.yaml (names from `pdiagram icons`).
     Externals without an AWS icon get a dark text chip; set `chip: SNOW` to choose its text.
3. `pdiagram check` until 0 errors; treat warnings (component not on the diagram, flow
   without a step, long names) as things to fix.
4. `pdiagram build`, then **read the PNG**. Look for crossing or crowded arrows, labels
   on top of each other, zones with lots of empty space. Fix by reordering zones,
   columns or cards in layout.yaml and rebuild.
5. Rebuild the documents/decks that show it: `pword build ...`, `pslides build ...`.
