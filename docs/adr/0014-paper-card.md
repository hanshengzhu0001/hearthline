# ADR-0014: Formulas and tables go on a picture
Status: accepted, 2026-12-24. Extends ADR-0013.

## Context
WeChat shows no LaTeX and no tables. One paragraph holding goal, method and formulas was unreadable.

## Decision
- The message is short and in plain words. A paper with an arXiv original also gets one picture: the problem and
  an analogy, the method step by step with each formula beside its step, a table of its symbols, a bar chart
  of one result, the limits, and one sentence to remember.
- It is written from the PDF. Chart numbers must occur in the PDF text, formulas must render, and a second
  model reading must report no error, within three attempts. Otherwise the text goes alone.
- The words in the picture pass `gate.decide()` separately. If they are held, only the text is sent.
- The picture is pasted. An empty box that visibly changes proves the frame is fresh; the name and history
  checks are the same as for text. The clipboard is restored after.

## Consequences
The formula and symbol meanings are checked by a model, not by a person.
