# HypoDoc Markdown 0.2.0-rc.1 Candidate

HypoDoc Markdown is a structured Markdown format for AI-maintained documents.
It keeps source files readable as Markdown while adding semantic directives that
renderers can map to PDF, HTML, editor previews, or other outputs.

This document defines the `0.2.0-rc.1` specification candidate. The feature
registry is the machine authority; renderers consume its contracts but do not
define HypoDoc semantics.

<!-- hypodoc-registry-facts:start -->
```json
{"ir_version":"hypodoc.ir/v1","protocol":"hypodoc.registry/v1","registry_digest":"sha256:159c5ea0f86efdc31c3d5005f1e7ebeafe5e795dec35eb822518f341d50f9768","spec_version":"0.2.0-rc.1"}
```
<!-- hypodoc-registry-facts:end -->

The Python candidate distribution is `hypodoc==0.2.0rc1`. It requires Pandoc
`3.10` with API `[1,23,1,2]`. Candidate status does not imply stable status,
renderer conformance, PDF fidelity, TeX correctness, or Hypo-LaTeX validation.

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

## Assessment Items

Assessment semantics use these directives:

| Directive | Meaning |
|---|---|
| `question` | reader prompt |
| `qa` | one associated assessment item |
| `choices` | source-ordered option container |
| `choice` | one option with a stable ID |
| `hint` | guidance that does not reveal correctness |
| `answer` | concise answer and structured correctness references |
| `solution` | fuller explanation or worked reasoning |

A standalone `.question` is prompt-only. Any canonical item that associates a
prompt with an answer or solution uses `.qa #id`. Its required `kind` is one of
`open`, `single-choice`, or `multiple-choice`.

The canonical single-choice form is:

```markdown
::::: {.qa #q1 kind="single-choice"}
::: {.question}
题目内容
:::

:::: {.choices}
::: {.choice #choice-a}
选项内容
:::
::::

::: {.answer choices="choice-a"}
答案内容
:::
:::::
```

Structured items contain exactly one `.question`, one non-empty `.choices`, and
one `.answer`. Every `.choice` has an explicit stable Pandoc identifier.
`answer choices="choice-a choice-c"` becomes an ordered string list in the
answer semantic node. This list expresses correctness only. Choice block order
expresses source order; renderer-generated A/B/C or numeric labels never enter
shared IR.

`single-choice` selects exactly one existing choice ID. `multiple-choice`
selects one or more existing choice IDs. References resolve only within the
same qa. Choice content may contain arbitrary Markdown blocks, including lists,
tables, and fenced CodeBlocks; CodeBlock text, blank lines, language classes,
indentation, and attributes use the global opaque-block invariant.

An open item omits `.choices` and retains free-form answer and solution blocks:

```markdown
:::: {.qa #proof-outline kind="open"}
::: {.question}
Outline the proof.
:::

::: {.answer}
State the invariant and apply induction.
:::

::: {.solution}
The worked reasoning remains part of shared semantic IR.
:::
::::
```

Question-family `style` values and their historical `text`/`inline` aliases are
renderer compatibility fields, not canonical assessment attributes.

### Assessment Compatibility

Compatibility mode can normalize an older grouped open qa that omitted its ID
and kind. It can also group one contiguous legacy `.question` followed by its
ungrouped hint, answer, or solution when that association is unique. The
generated qa identifier is `legacy-qa-N`, where `N` is the one-based qa
assessment ordinal in document source order after an unambiguous group has been
formed. Explicit identifiers reserve their names before allocation. If the
ordinal candidate is already reserved, normalization uses the lowest positive
unused `N`. This migration identity lets an author replace legacy source with
the corresponding canonical `.qa #legacy-qa-N kind="open"` form while keeping
the normalized `document` and `semantic_nodes` exactly equal. Multiple
ungrouped questions with answer-bearing siblings, or any non-contiguous
association, is ambiguous and rejected. Canonical mode never performs this
association. Normalization provenance is recorded only in the qa node's
`hypodoc.assessment-compatibility/v1` sidecar namespace as `grouped-open` or
`ungrouped-open`; it does not alter canonical semantic-node attributes.

## Answer Modes

`answer_mode` controls answer-bearing material:

| Mode | Behavior |
|---|---|
| `student` | hide `answer` and `solution` |
| `review` | show `answer` and `solution` for review builds |
| `teacher` | show `answer` and `solution` for instructor/maintainer builds |

Renderer CLI options may override frontmatter. The current precedence used by
`hypodoc-latex` is CLI option, then frontmatter, then `student`. Projection can
hide answer-bearing material in a rendered view, but validation never removes
`answer` or `solution` nodes from the shared document or semantic IR.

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

Canonical controlled tables use an attribute-only `.table` fenced div with an
explicit stable Pandoc identifier. The div contains exactly one ordinary
Markdown table and no other content.

```markdown
::: {#tab:checkpoint-map .table kind="checklist" caption="Checkpoint map"}

| Checkpoint | Evidence | Owner |
|---|---|---|
| Scope | Objective and requirements | Lead |
| Build | Generated PDF | Implementer |

:::
```

Canonical attributes:

| Attribute | Type | Meaning |
|---|---|---|
| Pandoc identifier | required stable ID | semantic identity and reference target |
| `kind` | `default`, `comparison`, `checklist`, or `rubric` | semantic table role; defaults to `default` |
| `caption` | optional string | semantic caption |

The contained Pandoc `Table` AST is the table content. HypoDoc does not parse a
table-specific Markdown dialect.

### Legacy table migration

Compatibility mode has one narrow legacy decoder. It runs only for a `.table`
whose first child is an unadorned `yaml` CodeBlock. The accepted top-level keys
are `type`, `long`, `density`, `width`, `caption`, `label`, `header`, `striped`,
and `columns`. Column entries accept only `align`, `width`, and `weight`, with
alignments `left`, `center`, or `right`.

Legacy `label` becomes the canonical stable ID. `caption` becomes the canonical
caption. Legacy `type` values `default`, `comparison`, `checklist`, and `rubric`
become canonical `kind`. The visual `type` values `cheatsheet`, `compact`, and
`long`, densities `compact`, `normal`, and `comfortable`, booleans for `long`,
`header`, and `striped`, numeric width/weight hints, and all column hints are
retained only in namespaced `compatibility_extensions` on the table node.
Decoder provenance is also sidecar-only.

Strict mode never decodes table YAML. Unknown, duplicate, malformed,
non-leading, wrong-language, or hybrid canonical/legacy configuration is
rejected. Other CodeBlocks remain opaque and ordinary Markdown tables remain
ordinary Pandoc content.

Width, density, pagination, striping, column layout, and LaTeX behavior are
renderer-owned and outside shared table semantics. Canonical authors and AI
systems must not express those controls on `.table`.

## References

Reference presentation is renderer-dependent in this candidate. The shared
semantic target contract is:

```markdown
::: {.ref target="fig:workflow"}
:::
```

The reference surface is expected to evolve after the core authoring blocks are
stable.

## Compatibility Expectations

A renderer evaluating HypoDoc Markdown 0.2.0-rc.1 should:

- preserve ordinary Markdown content
- reject unsupported HypoDoc directives with clear diagnostics
- implement project/document semantic blocks
- implement review question visibility modes
- implement figure directives with local asset resolution
- implement controlled tables or clearly document table limitations

Renderer styling is not part of this specification.

## Current Limits

- The `0.2.0-rc.1` candidate is not stable.
- Beamer/slides are out of scope for the first LaTeX/PDF renderer.
- Controlled table renderer behavior, including spans and pagination, is not standardized.
- HTML/editor-preview renderer behavior is not yet specified.
