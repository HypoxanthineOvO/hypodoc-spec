# HypoDoc Source Range Contract

HypoDoc diagnostics use half-open source ranges. `start` identifies the first
byte and display character covered by the diagnostic; `end` identifies the
first byte and display character after it.

Each position contains:

- `byte_offset`: zero-based offset in the original UTF-8 byte sequence.
- `line`: one-based source line.
- `column`: one-based Unicode code-point column within the logical line.

Line endings remain part of byte-offset accounting. A CRLF therefore advances
the next line's byte offset by two bytes. Display columns do not count CR or LF.
A leading UTF-8 BOM contributes three bytes to byte offsets but is not a visible
display column. Non-ASCII characters contribute their encoded UTF-8 byte width
to offsets and one code point to display columns.

Ranges are provided only for governed tokens recognized by the bounded source
index: initial top-level frontmatter keys, Div and CodeBlock fences, Pandoc
attributes/classes, and explicit IDs. Ordinary Markdown, implicit headings,
paragraph text, and arbitrary inline syntax have no source-position guarantee.

For an unknown Pandoc attribute, the range covers the complete attribute token,
from the first character of its key through the end of its value, including any
quotes and whitespace around `=`. Its canonical removal repair uses an empty
replacement string.

The source index is not a Markdown parser. Pandoc remains the sole semantic
authority, and every indexed token must align uniquely to a Pandoc JSON path by
parent, governed-source order, exact Attr value, explicit ID, and CodeBlock
payload digest. Unsupported containers, unclosed governed fences, duplicate
top-level metadata keys, and any missing or non-unique alignment are protocol
errors. No range is guessed after an alignment failure.

Source maps are validation evidence only. They are not included in canonical
IR `document`, `semantic_nodes`, or compatibility equality payloads.
