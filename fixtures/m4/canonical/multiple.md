::::: {.qa #q-multiple kind="multiple-choice"}
::: {.question}
Which properties belong to the shared assessment graph?
:::

:::: {.choices}
::: {.choice #choice-a}
Stable identity.

- survives reordering
- remains renderer-neutral

| Property | Owner |
|---|---|
| identity | Spec |

``` {#choice-code .python data-role="opaque"}
line one

  indented line
::: {.choice #not-a-node correct="true"}
```
:::

::: {.choice #choice-b}
Display label A/B/C.
:::

::: {.choice #choice-c}
Typed answer references.
:::
::::

::: {.answer choices="choice-a choice-c"}
Both stable identity and typed references.
:::

::: {.solution}
Source order controls presentation order; IDs carry correctness.
:::
:::::
