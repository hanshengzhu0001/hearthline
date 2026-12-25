# ADR-0016: The daily report goes as a PDF
Status: accepted, 2026-12-25. Extends ADR-0014.

## Context
The report was one long paragraph plus a picture. A picture has no links that open and no text to copy. The first
midnight picture was also held: "8.5 万张" (85,000 images) matched the money rule.

## Decision
- When a checked paper card exists, the report is one PDF: progress table, paper card, a question, links.
  Otherwise the text goes as before.
- The progress table only rearranges the report already written from the notes. Links are built from the arXiv id
  or printed in the paper; the model writes none.
- One long page as wide as a phone, so page breaks cut no formula or table. It prints badly.
- The report text passes the gate first, then the PDF's words together with its short note. If the PDF is held,
  fails or is not confirmed, the full text is sent instead and the owner is told.
- The PDF goes before the note, and a failed note never repeats the PDF.
- Files are pasted like pictures. The database must then show a message with the file's name.
- "万张", "万帧" and "万步" count things, not money.

## Observed
Sent to File Transfer and to one contact, both confirmed in the database. The midnight run itself has not used it yet.
