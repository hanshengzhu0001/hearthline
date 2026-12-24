# Attach papers, and cut long ones

Date: 2026-12-24
Status: Accepted

## Context
The owner wants to send his father paper PDFs, with long papers cut to the important pages.

## Decision
The model names an arXiv id; code downloads it from arxiv.org only. Papers over 12 pages are cut to at most 12: page 1 plus pages the model picks. The original is kept. A failed download or cut makes the message L3.

## Consequences
Papers outside arXiv are not covered. Sending the file still needs a working WeChat transport and goes through the gate.
