This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/app/api-reference/cli/create-next-app).

## Getting Started

First, run the development server:

```bash
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

You can start editing the page by modifying `app/page.tsx`. The page auto-updates as you edit the file.

This project uses [`next/font`](https://nextjs.org/docs/app/building-your-application/optimizing/fonts) to automatically optimize and load [Geist](https://vercel.com/font), a new font family for Vercel.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) for more details.

## Phase 5 Frontend Analytics

The frontend now consumes the backend feature-engineering API instead of recomputing the primary technical indicators locally.

Integrated:
- Backend indicator schema/version and warm-up metadata
- EMA/SMA, Bollinger Bands and VWAP chart overlays
- Ichimoku conversion/base/leading spans
- Rolling Volume Profile POC/VAH/VAL overlays
- RSI, MACD, ATR, Stochastic, Williams %R, CCI, ROC, ADX, OBV, MFI and returns panels
- High-low range percentage and rolling statistical panels
- Options PCR snapshot (OI and volume)
- Backend-derived technical summary with graceful unavailable-data states

## Phase 5 runtime

The frontend is a presentation layer for the quantitative analytics returned
by the FastAPI service. It does not recompute PCR, Max Pain, positioning, or
technical indicators. NSE derivatives are shown only for `.NS` symbols.

## Phase 6 — Research Intelligence

The terminal now includes a Research Intelligence panel for the local RAG foundation. For the selected symbol, authenticated users can submit a research question and inspect ranked evidence returned by:

```text
BGE-M3 → Qdrant → BGE-reranker-v2-m3
```

The UI shows retrieval/reranking scores and source links. It deliberately does not fabricate an AI answer when the knowledge store is empty or the local model runtime is unavailable. Qwen3-8B synthesis will consume this evidence layer after local Ollama inference is verified.

## Research Intelligence

The dashboard includes a Research Intelligence panel. It sends authenticated questions to `/api/v1/research/analyze`, renders structured AI research, data-quality state and supporting evidence, and keeps source links visible for provenance.

## Docker

The frontend is part of the root Docker Compose stack. From the repository root:

```powershell
docker compose up --build -d
```

The browser application is served at `http://localhost:3000` and calls the host API at `http://localhost:8000` through `NEXT_PUBLIC_API_URL`.
