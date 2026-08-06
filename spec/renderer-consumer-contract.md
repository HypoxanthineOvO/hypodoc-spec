# HypoDoc Renderer Consumer Contract 0.2.0-rc.1

This contract defines how a downstream renderer evaluates a HypoDoc candidate
without becoming a second semantic authority. It supports both consumers of
the executable reference IR and independent runtimes validated against the
reference conformance evidence.

<!-- hypodoc-registry-facts:start -->
```json
{"ir_version":"hypodoc.ir/v1","protocol":"hypodoc.registry/v1","registry_digest":"sha256:159c5ea0f86efdc31c3d5005f1e7ebeafe5e795dec35eb822518f341d50f9768","spec_version":"0.2.0-rc.1"}
```
<!-- hypodoc-registry-facts:end -->

The executable reference pipeline evaluates Spec `0.2.0-rc.1` with Python
distribution `0.2.0rc1`, IR `hypodoc.ir/v1`, Pandoc `3.10`, and Pandoc API
`[1,23,1,2]`. These exact versions define the reference oracle; they do not
require every independent renderer runtime to distribute or invoke Python and
Pandoc.

## Integration Modes

A renderer may use either integration mode:

1. **Reference IR consumer.** Run or consume output from the pinned reference
   pipeline, negotiate `hypodoc.ir/v1`, and follow the requirements below.
2. **Independent implementation.** Parse and validate HypoDoc using another
   runtime, then demonstrate the claimed syntax, semantics, normalization, and
   diagnostics against the versioned fixtures and reference outputs. Its own
   internal representation is renderer-owned and must not be called
   `hypodoc.ir/v1` unless it satisfies the complete IR schema.

## Required Consumer Behavior

1. Declare the accepted Spec range, profiles, features, and extensions. A
   reference IR consumer additionally declares `hypodoc.capability/v1`, IR
   versions, and Pandoc API versions.
2. Validate compatibility before rendering. A reference IR consumer uses the
   defined negotiation order. An independent implementation must provide an
   equivalent fail-closed boundary for unsupported Spec, profile, feature, and
   extension subsets.
3. A reference IR consumer treats `document` and `semantic_nodes` as canonical
   semantics and `compatibility_extensions` only as namespaced, optional data.
   An independent implementation compares a documented semantic projection to
   those reference results instead of treating its private AST as new shared
   authority.
4. Preserve source order, arbitrary choice blocks, CodeBlock opacity, stable
   symbols, and structured answer references. Renderer-generated labels do not
   enter semantic identity.
5. Keep layout, themes, answer projection, pagination, table density, PDF, and
   TeX implementation in the renderer repository.

The registry digest binds the exact semantic authority consumed. A downstream
project must record its integration mode, reference fixture or IR evidence,
runtime, renderer, PDF, and TeX evidence as applicable; this candidate bundle
intentionally records none. Stable status remains blocked.
