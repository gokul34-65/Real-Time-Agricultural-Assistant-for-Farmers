"""
FastAPI RAG Application — with Web Search Integration
Adds a /chat/enhanced endpoint that fetches live web results from
search-service and merges them with the local knowledge base context.
"""

from fastapi import FastAPI, HTTPException, UploadFile, File, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional
import logging
import os
import shutil
import requests
from pathlib import Path
from datetime import datetime

from rag_pipeline_ollama import DocumentLoader, TextChunker, VectorStore, OllamaRAG

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler("rag_api.log"), logging.StreamHandler()],
)
logger = logging.getLogger(__name__)

KNOWLEDGE_BASE_DIR = os.getenv("KNOWLEDGE_BASE_DIR", "./knowledge_base")
INDEX_PATH         = os.getenv("INDEX_PATH",         "./rag_index")
EMBEDDING_MODEL    = os.getenv("EMBEDDING_MODEL",    "all-MiniLM-L6-v2")
OLLAMA_MODEL       = os.getenv("OLLAMA_MODEL",       "gemma3:4b")
OLLAMA_URL         = os.getenv("OLLAMA_URL",         "http://ollama:11434")
SEARCH_SERVICE_URL = os.getenv("SEARCH_SERVICE_URL", "http://search-service:8082")

os.makedirs(KNOWLEDGE_BASE_DIR, exist_ok=True)

app = FastAPI(
    title="RAG Knowledge Base API",
    description="RAG system with optional live web search enrichment",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

vector_store: Optional[VectorStore] = None
rag_system:   Optional[OllamaRAG]   = None
is_initialized = False


# ── Pydantic Models ───────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    question:    str   = Field(...,  description="Question to ask")
    k:           int   = Field(3,    ge=1, le=10)
    temperature: float = Field(0.7,  ge=0.0, le=2.0)
    max_tokens:  int   = Field(512,  ge=50, le=2048)


class EnhancedChatRequest(BaseModel):
    question:      str   = Field(...,  description="Question to ask")
    k:             int   = Field(3,    ge=1, le=10)
    temperature:   float = Field(0.7,  ge=0.0, le=2.0)
    max_tokens:    int   = Field(512,  ge=50, le=2048)
    num_web_results: int = Field(3,    ge=1, le=10,
                                 description="Web results to fetch from search-service")
    use_web_search:  bool = Field(True, description="Toggle web search enrichment")


class ChatResponse(BaseModel):
    question:        str
    answer:          str
    sources:         List[str]
    chunks_retrieved: int
    model:           str
    timestamp:       str


class EnhancedChatResponse(BaseModel):
    question:         str
    answer:           str
    rag_sources:      List[str]
    web_sources:      List[str]
    chunks_retrieved: int
    web_results_used: int
    model:            str
    timestamp:        str
    web_search_used:  bool


class DocumentInfo(BaseModel):
    filename:    str
    filepath:    str
    size_bytes:  int
    uploaded_at: str
    file_type:   str


class SystemStatus(BaseModel):
    status:             str
    is_initialized:     bool
    model:              str
    documents_count:    int
    chunks_count:       int
    embedding_model:    str
    knowledge_base_dir: str
    search_service_url: str


class RebuildResponse(BaseModel):
    status:              str
    documents_processed: int
    chunks_created:      int
    message:             str


# ── Helpers ───────────────────────────────────────────────────────────────────

def initialize_rag_system():
    global vector_store, rag_system, is_initialized
    try:
        if not os.path.exists(f"{INDEX_PATH}_index.faiss"):
            logger.warning("No index found.")
            is_initialized = False
            return False

        vector_store = VectorStore(embedding_model_name=EMBEDDING_MODEL)
        vector_store.load(INDEX_PATH)
        logger.info(f"Loaded vector store with {len(vector_store.chunks)} chunks")

        rag_system = OllamaRAG(
            model_name=OLLAMA_MODEL,
            vector_store=vector_store,
            ollama_url=OLLAMA_URL,
        )
        logger.info(f"RAG system initialized with model: {OLLAMA_MODEL}")
        is_initialized = True
        return True
    except Exception as e:
        logger.error(f"Failed to initialize RAG system: {e}")
        is_initialized = False
        return False


def rebuild_index_sync():
    global vector_store, rag_system
    loader   = DocumentLoader()
    documents = loader.load_documents(KNOWLEDGE_BASE_DIR)
    if not documents:
        return {"documents_processed": 0, "chunks_created": 0}

    chunker = TextChunker(chunk_size=500, chunk_overlap=50)
    chunks  = chunker.chunk_documents(documents)

    vector_store = VectorStore(embedding_model_name=EMBEDDING_MODEL)
    vector_store.build_index(chunks)
    vector_store.save(INDEX_PATH)
    initialize_rag_system()

    return {"documents_processed": len(documents), "chunks_created": len(chunks)}


def get_documents_list() -> List[DocumentInfo]:
    docs = []
    for fp in Path(KNOWLEDGE_BASE_DIR).rglob("*"):
        if fp.is_file() and fp.suffix.lower() in [".pdf", ".txt"]:
            stat = fp.stat()
            docs.append(DocumentInfo(
                filename=fp.name,
                filepath=str(fp),
                size_bytes=stat.st_size,
                uploaded_at=datetime.fromtimestamp(stat.st_mtime).isoformat(),
                file_type=fp.suffix.lower()[1:],
            ))
    return docs


def fetch_web_results(question: str, num_results: int) -> dict:
    """Call search-service to get live web context."""
    try:
        resp = requests.post(
            f"{SEARCH_SERVICE_URL}/search",
            json={"query": question, "num_results": num_results, "rewrite": True},
            timeout=20,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        logger.warning(f"Search service unavailable: {e}")
        return {"results": [], "search_query": question}


def build_web_context(web_data: dict) -> str:
    """Format web results as numbered context blocks."""
    results = web_data.get("results", [])
    if not results:
        return ""
    lines = []
    for i, r in enumerate(results, 1):
        lines.append(f"[Web {i}] {r.get('title', '')}\nURL: {r.get('url', '')}\n{r.get('content', '')}")
    return "\n\n".join(lines)


# ── Startup ───────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup_event():
    logger.info("Starting RAG API Server...")
    initialize_rag_system()
    if not is_initialized:
        logger.warning("RAG system not initialized — upload documents and rebuild index.")
    else:
        logger.info("RAG API Server ready!")


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/")
def root():
    return {
        "message": "RAG Knowledge Base API v2",
        "endpoints": {
            "chat":          "POST /chat",
            "chat_enhanced": "POST /chat/enhanced",
            "upload":        "POST /documents/upload",
            "documents":     "GET  /documents",
            "rebuild":       "POST /index/rebuild",
            "status":        "GET  /status",
            "health":        "GET  /health",
        },
    }


@app.get("/health")
def health_check():
    return {"status": "healthy", "timestamp": datetime.now().isoformat(), "initialized": is_initialized}


@app.get("/status", response_model=SystemStatus)
def get_status():
    documents = get_documents_list()
    return SystemStatus(
        status="ready" if is_initialized else "not_initialized",
        is_initialized=is_initialized,
        model=OLLAMA_MODEL,
        documents_count=len(documents),
        chunks_count=len(vector_store.chunks) if vector_store else 0,
        embedding_model=EMBEDDING_MODEL,
        knowledge_base_dir=KNOWLEDGE_BASE_DIR,
        search_service_url=SEARCH_SERVICE_URL,
    )


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    """Standard RAG chat — knowledge base only."""
    if not is_initialized:
        raise HTTPException(status_code=503, detail="RAG system not initialized.")
    try:
        result = rag_system.query(
            question=request.question,
            k=request.k,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
        )
        return ChatResponse(
            question=result["question"],
            answer=result["answer"],
            sources=result["sources"],
            chunks_retrieved=len(result["retrieved_chunks"]),
            model=OLLAMA_MODEL,
            timestamp=datetime.now().isoformat(),
        )
    except Exception as e:
        logger.error(f"Chat failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chat/enhanced", response_model=EnhancedChatResponse)
def chat_enhanced(request: EnhancedChatRequest):
    """
    Enhanced RAG chat — merges live web search results from search-service
    with the local FAISS knowledge base before generating an answer.
    """
    if not is_initialized:
        raise HTTPException(status_code=503, detail="RAG system not initialized.")

    logger.info(f"Enhanced chat: {request.question!r}")

    # 1. Retrieve local RAG context
    retrieved_chunks = rag_system.vector_store.search(request.question, k=request.k)
    rag_context = "\n\n".join([
        f"[KB {i+1}] {c['chunk']['content']}"
        for i, c in enumerate(retrieved_chunks)
    ])

    # 2. Fetch web context (optional)
    web_data = {}
    web_context = ""
    web_sources = []
    if request.use_web_search:
        web_data    = fetch_web_results(request.question, request.num_web_results)
        web_context = build_web_context(web_data)
        web_sources = [r.get("url", "") for r in web_data.get("results", [])]

    # 3. Build combined prompt
    combined_context = rag_context
    if web_context:
        combined_context += f"\n\n--- Live Web Results ---\n{web_context}"

    prompt = f"""You are a helpful AI assistant with access to a local knowledge base and live web search results.
Answer the question using BOTH sources. Cite knowledge base chunks as [KB N] and web results as [Web N].

Context:
{combined_context}

Question: {request.question}

Answer:"""

    # 4. Generate answer via Ollama
    try:
        resp = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": request.temperature, "num_predict": request.max_tokens},
            },
            timeout=120,
        )
        resp.raise_for_status()
        answer = resp.json().get("response", "").strip()
    except Exception as e:
        logger.error(f"Ollama generation failed: {e}")
        raise HTTPException(status_code=502, detail=f"Ollama error: {e}")

    rag_sources = list({c["chunk"]["source"] for c in retrieved_chunks})

    return EnhancedChatResponse(
        question=request.question,
        answer=answer,
        rag_sources=rag_sources,
        web_sources=web_sources,
        chunks_retrieved=len(retrieved_chunks),
        web_results_used=len(web_data.get("results", [])),
        model=OLLAMA_MODEL,
        timestamp=datetime.now().isoformat(),
        web_search_used=request.use_web_search,
    )


@app.get("/documents", response_model=List[DocumentInfo])
def list_documents():
    return get_documents_list()


@app.post("/documents/upload")
def upload_document(file: UploadFile = File(...), auto_rebuild: bool = False):
    if not file.filename.lower().endswith((".pdf", ".txt")):
        raise HTTPException(status_code=400, detail="Only PDF and TXT files supported.")
    file_path = os.path.join(KNOWLEDGE_BASE_DIR, file.filename)
    if os.path.exists(file_path):
        raise HTTPException(status_code=400, detail=f"File already exists: {file.filename}")
    with open(file_path, "wb") as buf:
        shutil.copyfileobj(file.file, buf)
    response = {
        "status": "success",
        "filename": file.filename,
        "size_bytes": os.path.getsize(file_path),
        "index_rebuilt": False,
    }
    if auto_rebuild:
        result = rebuild_index_sync()
        response["index_rebuilt"] = True
        response["rebuild_stats"] = result
    return response


@app.delete("/documents/{filename}")
def delete_document(filename: str):
    file_path = os.path.join(KNOWLEDGE_BASE_DIR, filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"File not found: {filename}")
    os.remove(file_path)
    return {"status": "success", "message": f"Deleted {filename}"}


@app.post("/index/rebuild", response_model=RebuildResponse)
def rebuild_index(background_tasks: BackgroundTasks, background: bool = False):
    if background:
        background_tasks.add_task(rebuild_index_sync)
        return RebuildResponse(status="started", documents_processed=0, chunks_created=0,
                               message="Rebuild started in background.")
    result = rebuild_index_sync()
    return RebuildResponse(
        status="completed",
        documents_processed=result["documents_processed"],
        chunks_created=result["chunks_created"],
        message="Index rebuilt successfully.",
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
