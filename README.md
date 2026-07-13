# HypoDoc Spec

HypoDoc Spec defines HypoDoc Markdown, an AI-first structured Markdown format
for longform documents, project briefs, review questions, study material, and
table-heavy technical notes.

中文说明：HypoDoc Markdown 是一套面向 AI 写作工作流的结构化 Markdown 格式。作者维护 Markdown 源文件，具体 renderer 负责把它输出为 PDF、HTML、预览界面或其他格式。

## Status

This repository is the semantic authority for the HypoDoc Markdown
`0.2.0-rc.1` candidate. The matching Python distribution version is
`0.2.0rc1`; the IR protocol remains `hypodoc.ir/v1`.

This local candidate is for downstream renderer evaluation. It is not a stable
release and makes no renderer, PDF, TeX, or Hypo-LaTeX validation claim.

## Repository Contents

- `spec/hypodoc-markdown.md`: the normative candidate specification.
- `spec/migration.md`: source migration guidance.
- `spec/ai-authoring.md`: registry-led AI authoring guidance.
- `spec/renderer-consumer-contract.md`: downstream renderer obligations.
- `examples/`: small authoring examples.
- `fixtures/`: compatibility fixtures intended for renderer test suites.

## Design Boundaries

- HypoDoc Markdown is the source format.
- Renderers implement output backends such as LaTeX/PDF, HTML, editor preview,
  or future application exports.
- Renderer-specific styling, themes, and build pipelines belong in renderer
  repositories.
- Shared syntax, semantic block names, answer visibility semantics, and
  compatibility fixtures belong here.

Run `hypodoc registry check` from the repository root to verify that all four
candidate contract documents carry the exact registry-derived facts block.
`hypodoc conformance --manifest PATH --report PATH` atomically persists the
same canonical JSON line emitted on stdout.

## License

MIT.
