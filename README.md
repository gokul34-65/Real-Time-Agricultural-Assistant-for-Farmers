# AI Microservices — Integrated Setup

Combines the **Web Search** pipeline and the **RAG Knowledge Base** into a
fully Dockerised microservices architecture.

## Project Structure

```
project-root/
├── docker-compose.yml          ← start everything from here
├── web-search/
│   ├── search_service.py       ← NEW: FastAPI wrapper (port 8082)
│   ├── Dockerfile              ← NEW
│   ├── requirements_service.txt← NEW
│   ├── settings.yml            ← updated for Docker networking
│   └── app.py                  ← original CLI tool (unchanged)
└── rag/
    ├── app.py                  ← UPDATED: added /chat/enhanced endpoint
    ├── Dockerfile              ← NEW
    ├── rag_pipeline_ollama.py  ← unchanged
    └── requirements_api.txt    ← unchanged
```

## Services

| Service          | Port  | Description                              |
|------------------|-------|------------------------------------------|
| `ollama`         | 11434 | Shared LLM inference (gemma3:4b)         |
| `searxng`        | 8081  | Self-hosted meta search engine           |
| `search-service` | 8082  | Query rewrite + SearXNG REST wrapper     |
| `rag-api`        | 8000  | RAG knowledge base + enhanced chat API   |

## Quick Start

### Step 1 — Copy your existing files

Copy these files from your existing projects into the structure above:
- `rag/rag_pipeline_ollama.py`
- `rag/requirements_api.txt`

### Step 2 — Build and start everything

```powershell
cd project-root
docker compose up --build
```

First run pulls `gemma3:4b` (~3GB). This can take a few minutes.

### Step 3 — Upload your knowledge base documents

```powershell
# Upload your farmer Q&A data
curl -X POST "http://localhost:8000/documents/upload?auto_rebuild=true" `
  -F "file=@path\to\kisan_call_centre_qa.txt"
```

### Step 4 — Query the system

**Standard RAG (knowledge base only):**
```powershell
curl -X POST "http://localhost:8000/chat" `
  -H "Content-Type: application/json" `
  -d '{"question": "How often should I water paddy fields?"}'
```

**Enhanced chat (knowledge base + live web search):**
```powershell
curl -X POST "http://localhost:8000/chat/enhanced" `
  -H "Content-Type: application/json" `
  -d '{
    "question": "What are the latest subsidies for farmers in Tamil Nadu 2026?",
    "use_web_search": true,
    "num_web_results": 3
  }'
```

**Search only (just get web results):**
```powershell
curl -X POST "http://localhost:8082/search" `
  -H "Content-Type: application/json" `
  -d '{"query": "drip irrigation subsidy Tamil Nadu", "num_results": 5}'
```

## How the Integration Works

```
POST /chat/enhanced
      │
      ├─► search-service (port 8082)
      │         │
      │         ├─► Ollama: rewrite query
      │         └─► SearXNG: fetch web results
      │
      ├─► FAISS index: retrieve top-k local chunks
      │
      └─► Ollama: generate answer from BOTH contexts
```

The `/chat/enhanced` response includes:
- `answer` — final answer citing both [KB N] and [Web N]
- `rag_sources` — which local documents were used
- `web_sources` — which URLs were used
- `web_search_used` — whether web search was active

## Stopping & Restarting

```powershell
# Stop all services
docker compose down

# Start again (fast, no rebuild)
docker compose up

# Rebuild after code changes
docker compose up --build

# Wipe everything including volumes (⚠ deletes knowledge base & index)
docker compose down -v
```

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `rag-api` not initialized | Upload a document and call `POST /index/rebuild` |
| `search-service` returns 502 | Check SearXNG health: `http://localhost:8081` |
| Ollama model not found | Wait for `ollama-init` container to finish, or run `docker exec ollama ollama pull gemma3:4b` |
| Port conflict | Change the host port in `docker-compose.yml` (left side of `port: HOST:CONTAINER`) |

## API Docs

- RAG API:     http://localhost:8000/docs
- Search API:  http://localhost:8082/docs
- SearXNG UI:  http://localhost:8081
