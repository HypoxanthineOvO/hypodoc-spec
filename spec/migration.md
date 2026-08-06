# Migrating To HypoDoc Markdown 0.2.0-rc.1

This guide describes source migration into the candidate contract. The feature
registry remains the semantic authority.

<!-- hypodoc-registry-facts:start -->
```json
{"ir_version":"hypodoc.ir/v1","protocol":"hypodoc.registry/v1","registry_digest":"sha256:159c5ea0f86efdc31c3d5005f1e7ebeafe5e795dec35eb822518f341d50f9768","spec_version":"0.2.0-rc.1"}
```
<!-- hypodoc-registry-facts:end -->

The executable reference migration validator is `hypodoc==0.2.0rc1`; Pandoc is
pinned to `3.10` and API `[1,23,1,2]` so its normalization and diagnostics are
deterministic. The reference IR protocol deliberately remains
`hypodoc.ir/v1`. Independent migration tools need not ship this toolchain, but
they must compare their claimed behavior with its versioned fixtures and
reference outputs.

## Migration Order

1. Validate existing content in compatibility mode and retain its diagnostics.
2. Replace renderer metadata aliases with canonical `profile` where applicable.
3. Group associated assessments into `.qa #stable-id kind="..."`, give every
   choice a stable ID, and express correctness only through `.answer choices`.
4. Replace legacy table YAML with `.table #stable-id`, semantic `kind`, optional
   `caption`, and exactly one ordinary Pandoc table.
5. Revalidate in canonical mode and negotiate the emitted IR against the
   renderer capability manifest.

Compatibility sidecars preserve evidenced renderer hints and normalization
provenance. They never become canonical semantic attributes. Generic fenced
CodeBlocks remain opaque, including their text, whitespace, and attributes.

This candidate does not guarantee renderer layout, PDF output, TeX behavior,
or renderer compatibility. Those checks belong to downstream evaluation, and
stable adoption remains blocked until that evaluation is complete.
