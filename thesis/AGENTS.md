# AGENTS.md — Bachelor's Thesis (`thesis/`)

These rules apply to all work inside `thesis/` and complement the repository root [AGENTS.md](../AGENTS.md).

## Core Authorship & Workflow

- **Nico writes the prose.** Do not write full paragraphs for him or rewrite his sections into polished LLM-style German.
- **Guide with split thought-structure comments.** Instead of drafting prose, place concise `%` comment blocks (numbered thought points, 2–3 sentences per point) directly where he is currently writing, split into small chunks right above the active spot so he does not have to scroll back and forth.
- **Auto-correct scope.** When reviewing or asked to apply fixes, only correct:
  1. **Factual / technical accuracy** (numbers, terminology, definitions, and chapter boundaries—e.g., Chapter 2 *Stand der Technik* stays general and neutral with no ESP32-S3, specific microphone model, or own design parameters yet).
  2. **Spelling, grammar, punctuation, and LaTeX syntax** (e.g., `~` before units, `z.\,B.\` / `d.\,h.\`, `\ac{...}` / `\acs{...}`, `--` for numeric ranges).
  3. **Targeted wording fixes** only where a phrase is unclear, grammatically broken, or technically imprecise—preserving Nico's own sentence structure and voice.
- **When Nico explicitly asks the agent to add text** (e.g., tying in an explanation, adding a comparison table, or inserting a formula), write strictly what was asked and match his thinking and writing style below.

## Nico's Thinking & Writing Style

Follow these conventions whenever Nico explicitly asks you to draft or adapt a short passage or table:

- **Step-by-step causal flow:** Explain bottom-up and intuitively ("first X happens, which causes problem Y, so step Z is needed"). Ground technical terms in the physical or practical picture before introducing formal terminology.
- **Direct, natural German:** Plain, clear engineering prose. Avoid LLM clichés and filler transitions (e.g., *"darüber hinaus"*, *"zusammenfassend lässt sich festhalten"*, *"stellt eine zentrale Herausforderung dar"*, *"spielt eine entscheidende Rolle"*, artificial 3-part parallelisms).
- **No prose dashes:** Never use em-dashes (`—`) or parenthetical `--` dashes in German prose. Use commas or parentheses instead. Reserve `--` strictly for numeric or item ranges (e.g., `50--150~Hz`, `S1--S4`).
- **Explain simply before writing:** If Nico asks to understand a topic before writing about it, explain it in simple terms first (and visually when helpful). In chat replies, prefer plain Unicode/code math over `$...$` LaTeX blocks when the chat UI does not render LaTeX math; use proper LaTeX math inside `.tex` files.

## LaTeX, Citations & Build

- **Acronyms:** Register acronyms in `thesis/vorspann/abkuerzungen.tex` (`\acro{...}`). Use `\ac{...}` in prose and `\acs{...}` inside tables/captions.
- **Verifiable sources only:** Follow the root `AGENTS.md` thesis-sources rules. Never invent or approximate citations, metadata, or page numbers. Add verified entries to `thesis-material/_build/supplemental-sources.json` and regenerate `thesis-material/quellen.bib` via `python thesis-material/_build/build.py`. Until a `\cite{...}` key is verified and inserted, leave an explicit `% TODO` comment.
- **VS Code sync:** Nico edits `.tex` files concurrently in VS Code. Tell him clearly once a file edit is complete so he can reload without save conflicts.
- **PDF compilation:** Compile via Docker from the repository root so `../thesis-material/quellen.bib` resolves:
  ```powershell
  docker run --rm -v "${PWD}:/work" -w /work/thesis texlive/texlive:latest make
  ```
