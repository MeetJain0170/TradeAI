# TradeAI Design System (Impeccable — Operate Mode)

## Mode & Aesthetic Direction
- **Mode**: `Operate` — high-density trading and research workspace prioritizing scanability, alignment, and precision over ornament.
- **Visual World**: Institutional Dark Ledger — flat obsidian surfaces separated by hairline 1px rules, restrained teal-cobalt brand accent, and strict WCAG AA+ contrast.

## Color Tokens
- `--bg-canvas`: `#0B0D11` (page ground — solid, no decorative grid or radial blobs)
- `--bg-surface`: `#12151C` (primary panel & sidebar surface)
- `--bg-elevated`: `#181C25` (inputs, hover rows, segmented control tracks)
- `--border-subtle`: `#232834` (hairline 1px structural rules)
- `--border-strong`: `#323949` (active inputs & focused controls)
- `--text-primary`: `#F3F4F6` (16:1 on surface)
- `--text-secondary`: `#A3ADBF` (8.2:1 on surface)
- `--text-muted`: `#8B95A8` (5.8:1 on surface — WCAG AA compliant even for placeholders)
- `--accent`: `#14B8A6` (primary CTA & active navigation)
- `--positive`: `#22C55E` / text `#86EFAC`
- `--negative`: `#EF4444` / text `#FCA5A5`
- `--caution`: `#F59E0B` / text `#FCD34D`

## Craft Floor Rules Enforced
- **Zero nested cards**: Use whitespace, 1px hairline dividers, and typographic scale instead of cards inside cards.
- **Zero colored glow shadows**: Neutral elevation shadows only (`0 4px 16px rgba(0, 0, 0, 0.35)`).
- **Zero decorative grids or gradient text**.
- **Zero eyebrow kickers above headings**.
- **Consistent 1.75px-stroke SVG icons** (never Unicode emojis/glyphs as UI icons).
- **Tabular numerals (`tabular-nums`)** on all prices, percentages, and table figures.
