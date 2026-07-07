
# from fastapi import FastAPI, UploadFile, File, HTTPException
# from fastapi.middleware.cors import CORSMiddleware
# from pydantic import BaseModel

# from pypdf import PdfReader
# from rank_bm25 import BM25Okapi
# from sentence_transformers import SentenceTransformer

# import faiss
# import numpy as np
# import os
# import shutil
# import ollama

# # =========================================================
# # CONFIG
# # =========================================================

# UPLOAD_DIR = "uploaded_docs"
# CHUNK_SIZE = 500
# CHUNK_OVERLAP = 50
# TOP_K_BM25 = 8
# TOP_K_VECTOR = 8
# TOP_K_FINAL = 5

# os.makedirs(UPLOAD_DIR, exist_ok=True)

# # =========================================================
# # APP
# # =========================================================

# app = FastAPI(title="RAG Retrieval API")

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["http://localhost:3000"],
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# # =========================================================
# # GLOBAL STORES
# # =========================================================

# chunk_store = []
# tokenized_chunks = []
# bm25 = None
# faiss_index = None

# # 
# embedding_model = SentenceTransformer("all-MiniLM-L6-v2")

# # =========================================================
# # HELPERS
# # =========================================================

# def extract_text_from_pdf(filepath):
#     reader = PdfReader(filepath)

#     pages = []

#     for i, page in enumerate(reader.pages):
#         text = page.extract_text() or ""

#         if text.strip():
#             pages.append({
#                 "text": text,
#                 "page": i + 1
#             })

#     return pages


# def split_into_chunks(pages, doc_name):
#     chunks = []

#     for page in pages:
#         text = page["text"]

#         start = 0

#         while start < len(text):

#             chunk_text = text[start:start + CHUNK_SIZE].strip()

#             if chunk_text:
#                 chunks.append({
#                     "text": chunk_text,
#                     "doc": doc_name,
#                     "page": page["page"],
#                 })

#             start += CHUNK_SIZE - CHUNK_OVERLAP

#     return chunks


# def rebuild_indexes():

#     global bm25, faiss_index, tokenized_chunks

#     if not chunk_store:
#         return

#     # BM25
#     tokenized_chunks = [
#         c["text"].lower().split()
#         for c in chunk_store
#     ]

#     bm25 = BM25Okapi(tokenized_chunks)

#     # FAISS
#     texts = [c["text"] for c in chunk_store]

#     embeddings = embedding_model.encode(
#         texts,
#         convert_to_numpy=True
#     ).astype("float32")

#     dim = embeddings.shape[1]

#     faiss_index = faiss.IndexFlatL2(dim)

#     faiss_index.add(embeddings)


# def hybrid_retrieve(query):

#     if bm25 is None or faiss_index is None:
#         return []

#     # BM25
#     tokens = query.lower().split()

#     bm25_scores = bm25.get_scores(tokens)

#     bm25_top_idx = np.argsort(bm25_scores)[::-1][:TOP_K_BM25]

#     bm25_results = [
#         {
#             "chunk": chunk_store[i],
#             "score": float(bm25_scores[i])
#         }
#         for i in bm25_top_idx
#     ]

#     # FAISS
#     query_vec = embedding_model.encode(
#         [query],
#         convert_to_numpy=True
#     ).astype("float32")

#     distances, indices = faiss_index.search(
#         query_vec,
#         TOP_K_VECTOR
#     )

#     vector_results = [
#         {
#             "chunk": chunk_store[idx],
#             "score": float(1 / (1 + dist))
#         }
#         for idx, dist in zip(indices[0], distances[0])
#         if 0 <= idx < len(chunk_store)
#     ]

#     # Merge BM25 + Vector
#     combined = {}

#     for item in bm25_results:

#         key = item["chunk"]["text"]

#         combined[key] = {
#             "chunk": item["chunk"],
#             "score": item["score"] * 0.6
#         }

#     for item in vector_results:

#         key = item["chunk"]["text"]

#         if key in combined:
#             combined[key]["score"] += item["score"] * 0.4
#         else:
#             combined[key] = {
#                 "chunk": item["chunk"],
#                 "score": item["score"] * 0.4
#             }

#     reranked = sorted(
#         combined.values(),
#         key=lambda x: x["score"],
#         reverse=True
#     )

#     return [
#         item["chunk"]
#         for item in reranked[:TOP_K_FINAL]
#     ]

# # =========================================================
# # ROUTES
# # =========================================================

# @app.get("/")
# def root():

#     return {
#         "status": "Retrieval API running",
#         "total_chunks": len(chunk_store),
#     }


# @app.post("/upload")
# async def upload_pdf(file: UploadFile = File(...)):

#     if not file.filename.lower().endswith(".pdf"):
#         raise HTTPException(
#             status_code=400,
#             detail="Only PDF files allowed."
#         )

#     filepath = os.path.join(
#         UPLOAD_DIR,
#         file.filename
#     )

#     with open(filepath, "wb") as f:
#         shutil.copyfileobj(file.file, f)

#     pages = extract_text_from_pdf(filepath)

#     if not pages:
#         raise HTTPException(
#             status_code=400,
#             detail="Could not extract text from PDF."
#         )

#     new_chunks = split_into_chunks(
#         pages,
#         file.filename
#     )

#     chunk_store.extend(new_chunks)

#     rebuild_indexes()

#     return {
#         "filename": file.filename,
#         "pages": len(pages),
#         "chunks": len(new_chunks),
#         "total_chunks": len(chunk_store),
#     }

# # =========================================================
# # QUERY
# # =========================================================

# class QueryRequest(BaseModel):
#     question: str


# @app.post("/query")
# async def query(req: QueryRequest):

#     if not req.question.strip():
#         raise HTTPException(
#             status_code=400,
#             detail="Question cannot be empty."
#         )

#     if not chunk_store:
#         raise HTTPException(
#             status_code=400,
#             detail="No documents uploaded yet."
#         )

#     chunks = hybrid_retrieve(req.question)

#     # Build context from retrieved chunks
#     context = "\n\n".join([
#         c["text"][:1000]
#         for c in chunks
#     ])

#     prompt = f"""
# Answer the user's question using ONLY the context below.

# Context:
# {context}

# Question:
# {req.question}

# Answer:
# """

#     response = ollama.chat(
#         model="tinyllama",
#         messages=[
#             {
#                 "role": "user",
#                 "content": prompt
#             }
#         ]
#     )

#     answer = response["message"]["content"]

#     sources = [
#         {
#             "doc": c["doc"],
#             "page": c["page"],
#             "snippet": c["text"][:200] + "..."
#         }
#         for c in chunks
#     ]

#     return {
#         "answer": answer,
#         "sources": sources
#     }


# @app.get("/documents")
# def list_documents():

#     pdfs = [
#         f for f in os.listdir(UPLOAD_DIR)
#         if f.endswith(".pdf")
#     ]

#     return {
#         "documents": pdfs,
#         "total_chunks": len(chunk_store)
#     }


# @app.delete("/documents")
# def clear_documents():

#     global chunk_store
#     global tokenized_chunks
#     global bm25
#     global faiss_index

#     chunk_store = []
#     tokenized_chunks = []
#     bm25 = None
#     faiss_index = None

#     shutil.rmtree(UPLOAD_DIR)

#     os.makedirs(UPLOAD_DIR, exist_ok=True)

#     return {
#         "message": "All documents cleared."
#     }

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from pypdf import PdfReader
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer
from fastapi.responses import StreamingResponse

import faiss
import numpy as np
import os
import shutil
import ollama

# =========================================================
# CONFIG
# =========================================================

UPLOAD_DIR    = "uploaded_docs"
CHUNK_SIZE    = 500
CHUNK_OVERLAP = 50
TOP_K_BM25    = 8
TOP_K_VECTOR  = 8
TOP_K_FINAL   = 3          # fewer chunks = faster LLM response

OLLAMA_MODEL  = "tinyllama"
MAX_CONTEXT_CHARS_PER_CHUNK = 400   # smaller context = faster generation

os.makedirs(UPLOAD_DIR, exist_ok=True)

# =========================================================
# APP
# =========================================================

app = FastAPI(title="Full RAG API (Ollama)")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================================================
# GLOBAL STORES
# =========================================================

chunk_store      = []
tokenized_chunks = []
bm25             = None
faiss_index      = None
embedding_model  = SentenceTransformer("all-MiniLM-L6-v2")

# =========================================================
# WARM UP OLLAMA ON STARTUP
# =========================================================

@app.on_event("startup")
def warm_up_ollama():
    """Pre-load the Ollama model so the first real query isn't slow."""
    try:
        print(f"Warming up Ollama model '{OLLAMA_MODEL}'...")
        ollama.chat(
            model=OLLAMA_MODEL,
            messages=[{"role": "user", "content": "Hi"}],
        )
        print("Ollama warm-up complete.")
    except Exception as e:
        print(f"Ollama warm-up failed (is Ollama running?): {e}")

# =========================================================
# HELPERS
# =========================================================

def extract_text_from_pdf(filepath):
    reader = PdfReader(filepath)
    pages  = []
    for i, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        if text.strip():
            pages.append({"text": text, "page": i + 1})
    return pages


def split_into_chunks(pages, doc_name):
    chunks = []
    for page in pages:
        text  = page["text"]
        start = 0
        while start < len(text):
            chunk_text = text[start:start + CHUNK_SIZE].strip()
            if chunk_text:
                chunks.append({
                    "text": chunk_text,
                    "doc":  doc_name,
                    "page": page["page"],
                })
            start += CHUNK_SIZE - CHUNK_OVERLAP
    return chunks


def rebuild_indexes():
    global bm25, faiss_index, tokenized_chunks
    if not chunk_store:
        return

    tokenized_chunks = [c["text"].lower().split() for c in chunk_store]
    bm25             = BM25Okapi(tokenized_chunks)

    texts      = [c["text"] for c in chunk_store]
    embeddings = embedding_model.encode(texts, convert_to_numpy=True).astype("float32")
    dim        = embeddings.shape[1]
    faiss_index= faiss.IndexFlatL2(dim)
    faiss_index.add(embeddings)


def hybrid_retrieve(query):
    if bm25 is None or faiss_index is None:
        return []

    tokens       = query.lower().split()
    bm25_scores  = bm25.get_scores(tokens)
    bm25_top_idx = np.argsort(bm25_scores)[::-1][:TOP_K_BM25]
    bm25_results = [{"chunk": chunk_store[i], "score": float(bm25_scores[i])} for i in bm25_top_idx]

    query_vec          = embedding_model.encode([query], convert_to_numpy=True).astype("float32")
    distances, indices = faiss_index.search(query_vec, TOP_K_VECTOR)
    vector_results     = [
        {"chunk": chunk_store[idx], "score": float(1 / (1 + dist))}
        for idx, dist in zip(indices[0], distances[0])
        if 0 <= idx < len(chunk_store)
    ]

    combined = {}
    for item in bm25_results:
        key = item["chunk"]["text"]
        combined[key] = {"chunk": item["chunk"], "score": item["score"] * 0.6}
    for item in vector_results:
        key = item["chunk"]["text"]
        if key in combined:
            combined[key]["score"] += item["score"] * 0.4
        else:
            combined[key] = {"chunk": item["chunk"], "score": item["score"] * 0.4}

    reranked = sorted(combined.values(), key=lambda x: x["score"], reverse=True)
    return [item["chunk"] for item in reranked[:TOP_K_FINAL]]

# =========================================================
# ROUTES
# =========================================================

@app.get("/")
def root():
    return {"status": "Full RAG API running (Ollama)", "total_chunks": len(chunk_store)}


@app.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files allowed.")

    filepath = os.path.join(UPLOAD_DIR, file.filename)
    with open(filepath, "wb") as f:
        shutil.copyfileobj(file.file, f)

    pages = extract_text_from_pdf(filepath)
    if not pages:
        raise HTTPException(status_code=400, detail="Could not extract text from PDF.")

    new_chunks = split_into_chunks(pages, file.filename)
    chunk_store.extend(new_chunks)
    rebuild_indexes()

    return {
        "filename":     file.filename,
        "pages":        len(pages),
        "chunks":       len(new_chunks),
        "total_chunks": len(chunk_store),
    }


class QueryRequest(BaseModel):
    question: str


# @app.post("/query")
# async def query(req: QueryRequest):
#     """Full RAG: retrieve chunks + generate answer with Ollama."""
#     if not req.question.strip():
#         raise HTTPException(status_code=400, detail="Question cannot be empty.")
#     if not chunk_store:
#         raise HTTPException(status_code=400, detail="No documents uploaded yet.")

#     chunks = hybrid_retrieve(req.question)

#     if not chunks:
#         raise HTTPException(status_code=500, detail="Retrieval failed.")

#     # Build a short, focused context (keeps LLM fast)
#     context = "\n\n".join(
#         c["text"][:MAX_CONTEXT_CHARS_PER_CHUNK] for c in chunks
#     )

#     prompt = (
#         "Answer the question using ONLY the context below. "
#         "Be concise (2-3 sentences). If the answer is not in the context, "
#         "say 'I could not find that in the documents.'\n\n"
#         f"Context:\n{context}\n\n"
#         f"Question: {req.question}\n\n"
#         "Answer:"
#     )

#     try:
#         response = ollama.chat(
#             model=OLLAMA_MODEL,
#             messages=[{"role": "user", "content": prompt}],
#             options={"num_predict": 150},  # cap output length -> faster
#         )
#         answer = response["message"]["content"].strip()
#     except Exception as e:
#         raise HTTPException(
#             status_code=500,
#             detail=f"Ollama error: {e}. Make sure 'ollama serve' is running and '{OLLAMA_MODEL}' is pulled."
#         )

#     sources = [
#         {
#             "doc":     c["doc"],
#             "page":    c["page"],
#             "snippet": c["text"][:200] + "...",
#         }
#         for c in chunks
#     ]

#     return {"answer": answer, "sources": sources}

@app.post("/query")
async def query(req: QueryRequest):
    """Full RAG with streaming response from Ollama."""

    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    if not chunk_store:
        raise HTTPException(status_code=400, detail="No documents uploaded yet.")

    chunks = hybrid_retrieve(req.question)

    if not chunks:
        raise HTTPException(status_code=500, detail="Retrieval failed.")

    context = "\n\n".join(
        c["text"][:MAX_CONTEXT_CHARS_PER_CHUNK]
        for c in chunks
    )

    prompt = (
        "Answer the question using ONLY the context below. "
        "Be concise (2-3 sentences). If the answer is not in the context, "
        "say 'I could not find that in the documents.'\n\n"
        f"Context:\n{context}\n\n"
        f"Question: {req.question}\n\n"
        "Answer:"
    )

    async def generate():
        try:
            stream = ollama.chat(
                model=OLLAMA_MODEL,
                messages=[{"role": "user", "content": prompt}],
                stream=True,
                options={"num_predict": 150},
            )

            for chunk in stream:
                content = chunk["message"]["content"]
                if content:
                    yield content

        except Exception as e:
            yield f"\n\nError: {str(e)}"

    return StreamingResponse(
    generate(),
    media_type="text/plain"
)


@app.get("/documents")
def list_documents():
    pdfs = [f for f in os.listdir(UPLOAD_DIR) if f.endswith(".pdf")]
    return {"documents": pdfs, "total_chunks": len(chunk_store)}


@app.delete("/documents")
def clear_documents():
    global chunk_store, tokenized_chunks, bm25, faiss_index
    chunk_store      = []
    tokenized_chunks = []
    bm25             = None
    faiss_index      = None
    shutil.rmtree(UPLOAD_DIR)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    return {"message": "All documents cleared."}