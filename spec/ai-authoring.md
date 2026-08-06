# AI Authoring Guide For HypoDoc 0.2.0-rc.1

AI authors select semantic interfaces from the registry instead of inventing
visual markup. The registry `guidance`, attributes, and constraints are the
machine authority for every directive.

<!-- hypodoc-registry-facts:start -->
```json
{"ir_version":"hypodoc.ir/v1","protocol":"hypodoc.registry/v1","registry_digest":"sha256:159c5ea0f86efdc31c3d5005f1e7ebeafe5e795dec35eb822518f341d50f9768","spec_version":"0.2.0-rc.1"}
```
<!-- hypodoc-registry-facts:end -->

The executable reference validator is `hypodoc==0.2.0rc1`, with reference IR
`hypodoc.ir/v1` and Pandoc `3.10` / API `[1,23,1,2]`. These versions fix the
authoring oracle used to generate diagnostics and conformance evidence; an
independent authoring application may use another runtime when it proves the
claimed behavior against that evidence.

## Authoring Rules

- Choose a registry feature by `use_when`; use `not_when` and `contrast_with`
  to disambiguate adjacent meanings.
- Use ordinary Markdown for ordinary content and fenced divs only when the
  registry supplies the intended semantic interface.
- Give `.qa`, `.choice`, and `.table` the stable IDs required by the registry.
- Express choice correctness only with stable IDs in `.answer choices`.
- Put one ordinary Markdown table inside `.table`; use only semantic `kind` and
  optional `caption` as canonical table attributes.
- Keep code block content opaque. Never repair code by interpreting its text as
  HypoDoc configuration.
- Never invent theme, layout, width, pagination, visibility, A/B/C labels,
  `correct=true`, or other renderer decisions as document semantics.
- Treat validation errors as fail-closed constraints. Do not bypass unknown
  directives, attributes, profiles, features, or protocol versions.

AI output targets the semantic candidate only. It must not claim stable status
or renderer, PDF, or TeX verification. Passing a renderer's private
AST or preview does not by itself establish reference conformance.
