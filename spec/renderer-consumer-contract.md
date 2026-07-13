# HypoDoc Renderer Consumer Contract 0.2.0-rc.1

This contract defines how a downstream renderer evaluates a HypoDoc candidate
without becoming a second semantic authority.

<!-- hypodoc-registry-facts:start -->
```json
{"ir_version":"hypodoc.ir/v1","protocol":"hypodoc.registry/v1","registry_digest":"sha256:159c5ea0f86efdc31c3d5005f1e7ebeafe5e795dec35eb822518f341d50f9768","spec_version":"0.2.0-rc.1"}
```
<!-- hypodoc-registry-facts:end -->

The consumer evaluates Spec `0.2.0-rc.1`, Python distribution `0.2.0rc1`, IR
`hypodoc.ir/v1`, Pandoc `3.10`, and Pandoc API `[1,23,1,2]`.

## Required Consumer Behavior

1. Declare `hypodoc.capability/v1` with renderer identity, renderer version,
   accepted Spec range, IR versions, Pandoc API versions, profiles, features,
   and extensions.
2. Negotiate before rendering. Unsupported schema, Spec, IR, Pandoc API,
   profile, or feature subsets fail closed in the runtime-defined order.
3. Treat `document` and `semantic_nodes` as canonical semantics. Treat
   `compatibility_extensions` only as namespaced, optional compatibility data.
4. Preserve source order, arbitrary choice blocks, CodeBlock opacity, stable
   symbols, and structured answer references. Renderer-generated labels do not
   enter semantic identity.
5. Keep layout, themes, answer projection, pagination, table density, PDF, and
   TeX implementation in the renderer repository.

The registry digest binds the exact semantic authority consumed. A downstream
project must record its own runtime, renderer, PDF, and TeX evidence; this
candidate bundle intentionally records none. Stable status remains blocked.
