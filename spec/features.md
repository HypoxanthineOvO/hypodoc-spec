# HypoDoc Executable Feature Surface

This document is the normative prose view of `registry/features.json`. The
registry remains the machine authority. Feature IDs, status, canonical class,
constraints, compatibility mappings, and AI guidance must have a corresponding
row here; changes to either side require an exact drift review.

## Document Metadata

| Field | Feature ID | Type | Canonical role |
|---|---|---|---|
| `title` | `metadata.title` | string | document title |
| `subtitle` | `metadata.subtitle` | string | optional subtitle |
| `author` | `metadata.author` | string | author or maintainer |
| `date` | `metadata.date` | string | document date |
| `profile` | `profile` | enum | `core`, `book`, `article`, or `beamer` |

`core` is the default profile. `book`, `article`, and `beamer` classify semantic
document shape for capability negotiation; they do not add renderer layout or
theme data to semantic nodes.

## Executable Features

| Feature ID | Canonical class | Status | Core attributes | Constraint roles |
|---|---|---|---|---|
| `note` | `.note` | implemented | `title` | block content |
| `tip` | `.tip` | implemented | `title` | block content |
| `warning` | `.warning` | implemented | `title` | block content |
| `summary` | `.summary` | implemented | `title` | block content |
| `objective` | `.objective` | implemented | `title` | block content |
| `info` | `.info` | implemented | `title` | block content |
| `task` | `.task` | implemented | `title` | block content |
| `requirement` | `.requirement` | implemented | `title` | block content |
| `deliverable` | `.deliverable` | implemented | `title` | block content |
| `checklist` | `.checklist` | implemented | `title` | block content |
| `rubric` | `.rubric` | implemented | `title` | block content |
| `question` | `.question` | implemented | `title`, `label`, `numbered` | block content, symbol definition |
| `hint` | `.hint` | implemented | `title` | block content |
| `answer` | `.answer` | implemented | `title`, typed `choices` ID list | qa parent, block content, scoped references |
| `solution` | `.solution` | implemented | `title` | block content |
| `qa` | `.qa #id` | implemented | `title`, `kind` | required stable ID, semantic children, conditional cardinality |
| `figure` | `.figure` | implemented | `src`, `caption`, `label` | required `src`, empty content, symbol definition |
| `ref` | `.ref` | implemented | `target` | required `target`, empty content, resolved reference |
| `choices` | `.choices` | implemented | none | qa parent, one or more choice children |
| `choice` | `.choice #id` | implemented | none | required stable ID, choices parent, arbitrary block content |
| `table` | `.table #id` | implemented | `kind`, `caption` | required stable ID, exactly one Pandoc Table block, symbol definition |

## Assessment Graph

Every associated assessment uses `.qa #stable-id kind="..."`. The `kind` enum
is `open`, `single-choice`, or `multiple-choice`. A structured item has exactly
one `.question`, exactly one non-empty `.choices`, and one `.answer`. Every
`.choice` has an explicit Pandoc identifier. The answer's `choices` attribute
is normalized in semantic IR to an ordered list of stable choice IDs.

Choice block order remains source order. It does not define correctness and no
renderer label such as A/B/C or a numeric position enters shared IR. References
resolve only to choices in the same qa. Open items omit `.choices`; their
free-form answer and solution remain in the shared semantic document.

Standalone `.question` is prompt-only. Canonical answer and solution blocks
must be inside qa. Compatibility mode may normalize an older open qa or one
contiguous ungrouped question/answer sequence when association is unique. It
rejects ambiguous multi-question association instead of guessing.

## Compatibility Boundary

Canonical sources do not contain renderer fields. Strict mode rejects every row
below with a located repair. Compatibility mode accepts only the registry values
and stores them under `compatibility_extensions`; unknown fields remain errors.

| Legacy field | Target | Compatibility action |
|---|---|---|
| metadata `document_type` | canonical metadata `profile` | map documented aliases to `book`, `article`, or `beamer`; retain legacy evidence in document sidecar |
| metadata `documentclass` | canonical metadata `profile` | map `book`, `article`, or `beamer`; retain legacy evidence in document sidecar |
| metadata `theme` | document sidecar | renderer hint only |
| metadata `answer_mode` | document sidecar | renderer answer-projection hint only |
| metadata `layout` | document sidecar | renderer layout hint, including `cheatsheet` |
| metadata `palette`, `aspectratio`, `footline`, `logo` | document sidecar | renderer hints only |
| `style` on question-family nodes | node sidecar | renderer hint; includes evidenced `text` and `inline` aliases |
| `width`, `placement` on `figure` | node sidecar | renderer hints only |
| unambiguous legacy open assessment shape | canonical `qa #legacy-qa-N kind="open"` plus normalized qa node sidecar | allocate the document-order assessment ordinal, falling back to the lowest unused positive suffix on collision; record `grouped-open` or `ungrouped-open` under `hypodoc.assessment-compatibility/v1` |
| first leading `yaml` CodeBlock in a legacy `.table` | canonical `.table #id` attributes plus table-node sidecars | map `label`, semantic `type`, and `caption`; remove the CodeBlock; retain decoder provenance and renderer-only hints outside core semantics |

Theme, layout, answer visibility, width, placement, palette, aspect ratio,
footline, logo, table density, table width, pagination, striping, header policy,
and column layout never enter core semantic node attributes. The table decoder
accepts only the ledger-evidenced keys and values. It rejects unknown, duplicate,
malformed, non-leading, and wrong-language configuration rather than guessing.

## Table Semantics

A canonical controlled table is `.table #stable-id` containing exactly one
ordinary Pandoc `Table` block and no other block. `kind` is the enum `default`,
`comparison`, `checklist`, or `rubric`; omitting it produces the semantic default
`default`. `caption` is an optional string. The table's Pandoc identifier is its
stable semantic identity and participates in the shared symbol graph.

Canonical table syntax has no YAML CodeBlock. In compatibility mode only, one
explicitly registered decoder may consume the first leading `yaml` CodeBlock of
a legacy `.table`. Legacy `label`, semantic `type`, and `caption` map to the same
canonical ID/kind/caption payload. Visual type values (`cheatsheet`, `compact`,
and `long`) and `long`, `density`, `width`, `header`, `striped`, and per-column
alignment/width/weight remain namespaced node sidecars. Renderer pagination,
width, density, and LaTeX behavior are outside shared semantics.

## Renderer Capability Identity

A `hypodoc.capability/v1` manifest declares both the renderer identifier in
`renderer` and its required version in `renderer_version`. These identity
fields are reported unchanged by `hypodoc.negotiation/v1`; they do not define
syntax, defaults, content models, or other semantic rules.

## AI Guidance

The executable `guidance` object on every registry feature/profile contains
`use_when`, `not_when`, and `contrast_with`. AI authoring must consult those
fields rather than infer roles from visual appearance. In particular:

- use `objective` for outcomes, `task` for actions, and `deliverable` for artifacts;
- use `requirement` for mandatory rules, `tip` for optional advice, and `rubric` for evaluation criteria;
- use standalone `question` only for a prompt with no associated material, and use stable-ID `qa` for complete assessment items;
- use `choices` for source-ordered options, `choice #id` for each option, and `answer choices="..."` only for correctness by stable IDs;
- use `hint` for guidance, `answer` for concise expected answers, and `solution` for worked reasoning, retaining answer-bearing nodes in shared IR;
- use `figure` to define a labeled asset and `ref` only for a declared label;
- use `.table #stable-id` around exactly one Markdown table, choosing only a semantic `kind` and optional `caption` as canonical attributes;
- do not author position, A/B/C labels, `correct=true`, layout, visibility, or renderer style as assessment semantics;
- do not put table YAML, width, density, pagination, striping, header, or column layout into canonical table authoring;
- do not put renderer fields into canonical sources.
