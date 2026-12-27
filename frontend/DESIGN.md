# TradeAI Design System (`DESIGN.md`)

> Governed by `pbakaus/impeccable`, `leonxlnx/taste-skill`, and Figma Fintech Token principles.

## Design Read
- **Audience:** Everyday Indian & US retail investors (Investor Mode) and quant engineers (Developer Mode).
- **Aesthetic:** Editorial, calm, institutional fintech (high numeric trust, zero decorative clutter).
- **Dials:** `DESIGN_VARIANCE = 3/10` · `MOTION_INTENSITY = 4/10` · `VISUAL_DENSITY = 5/10`.

## Token Rules
1. **Typography:** Single UI sans (`Plus Jakarta Sans`) + technical monospace (`JetBrains Mono`) with `font-variant-numeric: tabular-nums lining-nums` on every price, P&L, Sharpe, and percentage cell.
2. **Color Space (OKLCH):** Perceptually uniform semantic tokens (`--accent-primary`, `--positive-ink`, `--negative-ink`, `--caution-ink`) guaranteeing WCAG AA (`>= 4.5:1`) in both Dark and Light modes.
3. **Subtraction Over Addition:** Never nest cards inside cards inside cards. Prefer `1px` hairlines (`--border-subtle`) and spacing (`16px` / `24px`) over heavy borders.
4. **Progressive Disclosure:** At most **1 primary CTA** and **<= 4 top-level KPIs** per screen; group secondary views behind clean sub-tabs.
5. **Zero Hardcoded Light-Breaking Classes:** Always use CSS variables (`var(--text-primary)`, `var(--text-secondary)`, `var(--glass-tile)`) instead of hardcoded `text-white/*` or `bg-white/*`.
