# HypoDoc Markdown 0.1 Draft

HypoDoc Markdown is a structured Markdown format for AI-maintained documents.
It keeps source files readable as Markdown while adding semantic directives that
renderers can map to PDF, HTML, editor previews, or other outputs.

This document defines the current 0.1 draft. It is intentionally small and
based on the features implemented by the first renderer, `hypodoc-latex`.

## Goals

- Keep authoring in Markdown.
- Make document intent explicit through semantic blocks.
- Let AI agents edit sources safely without writing raw renderer code.
- Allow multiple renderers to share one source format.
- Keep renderer styling separate from authoring semantics.

## Document Model

A HypoDoc Markdown file is an ordinary Markdown document with optional YAML
frontmatter and optional fenced div directives.

```markdown
---
title: Example Document
author: Example Author
theme: classic-readable
answer_mode: student
---

# Introduction

Ordinary Markdown remains valid.
```

Frontmatter fields are renderer-advisory unless stated otherwise. Common fields:

| Field | Meaning |
|---|---|
| `title` | document title |
| `subtitle` | optional subtitle |
| `author` | author or maintainer |
| `date` | document date |
| `theme` | renderer theme preset |
| `answer_mode` | answer visibility mode |

## Directive Syntax

HypoDoc Markdown uses Pandoc-style fenced divs:

```markdown
::: {.directive key="value"}
Content.
:::
```

Directive names and attributes are lowercase. Renderers may reject unsupported
directives instead of silently ignoring them.

## Callouts

General callout directives:

| Directive | Meaning |
|---|---|
| `note` | neutral note or aside |
| `tip` | helpful suggestion |
| `warning` | risk or caution |
| `summary` | recap or closing summary |

Example:

```markdown
::: {.note title="Note"}
This is a neutral aside.
:::
```

## Project And Teaching Blocks

Semantic project/document blocks describe intent without forcing a course-only
schema.

| Directive | Meaning |
|---|---|
| `objective` | expected outcome |
| `info` | context, assumptions, dates, materials, constraints |
| `task` | work unit or action |
| `requirement` | mandatory rule or acceptance constraint |
| `deliverable` | artifact or evidence to provide |
| `checklist` | completion checks |
| `rubric` | grading, review, acceptance, or evaluation criteria |

All project/document blocks support `title`.

```markdown
::: {.task title="Implementation Task"}
Build the PDF and record validation commands.
:::
```

## Review Questions

Review question documents use:

| Directive | Meaning |
|---|---|
| `question` | reader prompt |
| `hint` | visible guidance |
| `answer` | concise expected answer |
| `solution` | fuller explanation or worked reasoning |
| `qa` | grouped container for a full question item |

`question` attributes:

| Attribute | Meaning |
|---|---|
| `title` | display title |
| `label` | renderer label or reference target |
| `numbered` | `true` or `false`; default is numbered |
| `style` | `outline`, `card`, or `plain` |

Canonical question styles:

| Style | Meaning |
|---|---|
| `outline` | default light framed question |
| `card` | strong review-card question |
| `plain` | text-first non-card question |

Compatibility aliases: `text` and `inline` mean `plain`. New sources should use
the canonical `plain` spelling.

```markdown
::: {.question title="Plain Question" style="plain"}
Explain the reasoning in ordinary text flow.
:::

::: {.hint title="Hint" style="plain"}
Start from the definition.
:::
```

Grouped question item:

```markdown
::: {.qa title="Review Item"}
::: {.question title="Question" numbered="false"}
What should be checked first?
:::

:::hint
Look at the source contract.
:::

:::answer
Check the public source and build evidence.
:::

:::solution
Separate public validation from private corpus validation.
:::
:::
```

## Answer Modes

`answer_mode` controls answer-bearing material:

| Mode | Behavior |
|---|---|
| `student` | hide `answer` and `solution` |
| `review` | show `answer` and `solution` for review builds |
| `teacher` | show `answer` and `solution` for instructor/maintainer builds |

Renderer CLI options may override frontmatter. The current precedence used by
`hypodoc-latex` is CLI option, then frontmatter, then `student`.

## Figures

Figure directives describe local assets without raw renderer code.

```markdown
::: {.figure label="fig:workflow" src="assets/workflow.png" caption="Workflow overview" width="0.92" placement="H"}
:::
```

Common attributes:

| Attribute | Meaning |
|---|---|
| `src` | local image path |
| `caption` | visible caption |
| `label` | reference target |
| `width` | renderer width hint, often a fraction such as `0.92` |
| `placement` | renderer placement hint |

`placement="H"` means source-order fixed placement in the LaTeX/PDF renderer.

## Controlled Tables

Controlled tables use a `.table` fenced div with optional YAML configuration
followed by exactly one Markdown table.

````markdown
::: {.table}
```yaml
type: checklist
density: compact
caption: Checkpoint map
label: tab:checkpoint-map
columns:
  - align: left
    width: 0.24
  - align: left
    width: 0.46
  - align: left
    width: 0.22
```

| Checkpoint | Evidence | Owner |
|---|---|---|
| Scope | Objective and requirements | Lead |
| Build | Generated PDF | Implementer |

:::
````

Supported table config keys:

| Key | Meaning |
|---|---|
| `type` | table pattern |
| `long` | force long-table behavior |
| `density` | row spacing density |
| `width` | whole table width hint |
| `caption` | table caption |
| `label` | reference target |
| `header` | whether the first row is a header |
| `striped` | whether alternating row shading is requested |
| `columns` | per-column layout hints |

Supported `type` values:

| Type | Use |
|---|---|
| `default` | general controlled table |
| `comparison` | option/model/capability comparison |
| `checklist` | status, evidence, or handoff checks |
| `rubric` | grading, review, acceptance, or evaluation criteria |
| `cheatsheet` | dense quick-reference table |
| `compact` | generic dense table |
| `long` | multi-page table |

Supported densities: `compact`, `normal`, `comfortable`.

Column config supports `align`, `width`, and `weight`. Alignments are `left`,
`center`, and `right`. Current controlled tables do not support row spans or
column spans.

## References

Reference directives are renderer-dependent in 0.1. Renderers may support:

```markdown
::: {.ref target="fig:workflow"}
:::
```

The reference surface is expected to evolve after the core authoring blocks are
stable.

## Compatibility Expectations

A renderer that implements HypoDoc Markdown 0.1 should:

- preserve ordinary Markdown content
- reject unsupported HypoDoc directives with clear diagnostics
- implement project/document semantic blocks
- implement review question visibility modes
- implement figure directives with local asset resolution
- implement controlled tables or clearly document table limitations

Renderer styling is not part of this specification.

## Current Limits

- The 0.1 draft is not stable.
- Beamer/slides are out of scope for the first LaTeX/PDF renderer.
- Controlled table row spans and column spans are not standardized.
- HTML/editor-preview renderer behavior is not yet specified.
