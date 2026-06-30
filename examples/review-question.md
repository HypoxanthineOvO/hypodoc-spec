---
title: HypoDoc Markdown Review Question Example
answer_mode: review
---

# Review Item

::: {.question title="Plain Question" style="plain"}
Explain why public validation and private corpus validation should be reported
separately.
:::

::: {.hint title="Hint" style="plain"}
Think about what can be committed and quoted safely.
:::

::: {.answer title="Answer" style="plain"}
Public validation is reproducible from committed files; private validation uses
real local material that must not be exposed.
:::

::: {.solution title="Solution" style="plain"}
Keep public fixtures and tests in the repository. Keep real-corpus inputs and
generated results under ignored local paths, and report only sanitized pass/fail
summaries.
:::
