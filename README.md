# HypoDoc Spec

HypoDoc Spec defines HypoDoc Markdown, an AI-first structured Markdown format
for longform documents, project briefs, review questions, study material, and
table-heavy technical notes.

中文说明：HypoDoc Markdown 是一套面向 AI 写作工作流的结构化 Markdown 格式。作者维护 Markdown 源文件，具体 renderer 负责把它输出为 PDF、HTML、预览界面或其他格式。

## Status

This repository is an early draft specification. The current public target is
HypoDoc Markdown 0.1.

The first implementation is `hypodoc-latex`, a LaTeX/PDF renderer and CLI that
can convert HypoDoc Markdown to reviewable TeX and compiled PDF output.

## Repository Contents

- `spec/hypodoc-markdown.md`: the current HypoDoc Markdown 0.1 draft.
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

## License

MIT.
