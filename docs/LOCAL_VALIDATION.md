# TradeAI — Windows Docker Validation

Run these commands from the repository root.

## 1. Build and start the entire stack

```powershell
docker compose up --build -d
```

The first clean run may take a long time because the API image installs PyTorch/CUDA dependencies and `rag-models` downloads BGE-M3 and BGE-reranker-v2-m3. Ollama downloads Qwen3-8B. Persistent volumes make subsequent starts much faster.

## 2. Check services

```powershell
docker compose ps
```

Expected services:

```text
postgres    healthy
redis       healthy
qdrant      healthy
ollama      healthy
migrate     exited (0)
rag-models  exited (0)
api         healthy
frontend    running
```

## 3. Check API

```powershell
Invoke-WebRequest http://localhost:8000/health
Start-Process http://localhost:8000/docs
```

## 4. Check Ollama and Qwen

```powershell
(Invoke-RestMethod http://localhost:11434/api/tags).models | Select-Object name,size

docker exec tradeai-ollama ollama run qwen3:8b "In one sentence, explain what RSI measures in stock trading."

docker exec tradeai-ollama ollama ps
```

During inference, `ollama ps` should show Qwen loaded on the GPU on an NVIDIA Docker setup.

## 5. Check API-to-Ollama connectivity

```powershell
docker exec tradeai-api-1 python -c "import urllib.request; print(urllib.request.urlopen('http://ollama:11434/api/tags').read().decode())"
```

## 6. Authenticate

Use the existing `/api/v1/auth/...` endpoints in Swagger to register/login and obtain an access token. Do not commit the token.

In Swagger, click **Authorize** and enter the access token.

## 7. Test RAG ingestion

The request body is wrapped under `document`:

```json
{
  "document": {
    "title": "TradeAI RAG Test",
    "content": "TradeAI uses retrieval augmented generation to retrieve evidence from a vector database before local Qwen synthesis.",
    "source": "TradeAI Test",
    "source_url": "https://example.com/tradeai-rag-test",
    "document_type": "RESEARCH",
    "symbol": "RELIANCE.NS"
  }
}
```

Use `POST /api/v1/rag/ingest` in Swagger.

## 8. Test RAG search

```json
{
  "query": "How does TradeAI use retrieval augmented generation?",
  "symbol": "RELIANCE.NS",
  "top_k": 5,
  "top_n": 3
}
```

Use `POST /api/v1/rag/search`.

A successful response should contain `candidates` and ranked `evidence` with `retrieval_score` and `rerank_score`.

## 9. Test news

Use `POST /api/v1/research/news`:

```json
{
  "symbol": "RELIANCE.NS",
  "limit": 10
}
```

Do not include a research `question` in this endpoint. It is a news-discovery endpoint.

## 10. Test complete research

Use `POST /api/v1/research/analyze`:

```json
{
  "symbol": "RELIANCE.NS",
  "question": "Give me a concise research brief covering the company's origin, business model, current market context, recent news, risks and catalysts.",
  "top_k": 20,
  "top_n": 5,
  "refresh_news": true
}
```

The response should contain deterministic technical/fundamental/news/event fields plus an AI-generated summary and evidence. If Qwen is unavailable, the deterministic sections still return and `data_quality.llm` is `unavailable`.

## 11. Test the frontend

```powershell
Start-Process http://localhost:3000
```

Login, select a stock, open **Research Intelligence**, enter a question, and run the analysis.

## 12. Logs

```powershell
docker compose logs --tail=200 api
docker compose logs --tail=200 ollama
docker compose logs --tail=200 rag-models
docker compose logs --tail=200 migrate
```

## 13. Clean reproducibility test

To verify that the repository can rebuild from scratch, remove the containers and volumes only when you are comfortable deleting local development data:

```powershell
docker compose down -v --remove-orphans
docker compose up --build -d
```

This deliberately deletes PostgreSQL, Qdrant, Ollama and Hugging Face caches, so the next run performs a complete cold bootstrap.
