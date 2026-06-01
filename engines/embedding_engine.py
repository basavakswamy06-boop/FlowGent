import os
import json
import numpy as np
import google.generativeai as genai
import faiss
from typing import List, Dict
from dotenv import load_dotenv

load_dotenv()

EMBEDDING_DIM = 768
INDEX_FILE = 'data/faiss.index'
IDS_FILE = 'data/faiss_ids.json'

def get_embedding_model():
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("No Gemini API key configured")
    genai.configure(api_key=api_key)
    return 'models/gemini-embedding-001'

def generate_embedding(text: str) -> np.ndarray:
    model_name = get_embedding_model()
    try:
        response = genai.embed_content(
            model=model_name,
            content=text,
            task_type="retrieval_document"
        )
        return np.array(response['embedding'], dtype=np.float32)
    except Exception as e:
        print(f"[EmbeddingEngine] Error generating embedding: {e}")
        return np.zeros(EMBEDDING_DIM, dtype=np.float32)

def batch_generate_embeddings(texts: List[str]) -> np.ndarray:
    model_name = get_embedding_model()
    try:
        response = genai.embed_content(
            model=model_name,
            content=texts,
            task_type="retrieval_document"
        )
        return np.array([r for r in response['embedding']], dtype=np.float32)
    except Exception as e:
        print(f"[EmbeddingEngine] Error batch generating embeddings: {e}")
        return np.zeros((len(texts), EMBEDDING_DIM), dtype=np.float32)

class VectorStore:
    _instance = None
    
    def __init__(self):
        self.index = None
        self.product_ids = []
        self._load_or_build_index()
        
    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
        
    def _load_or_build_index(self):
        # Only load a pre-built index — never auto-rebuild on startup
        # (rebuilding 400+ products hits the embedding API quota instantly)
        if os.path.exists(INDEX_FILE) and os.path.exists(IDS_FILE):
            try:
                self.index = faiss.read_index(INDEX_FILE)
                with open(IDS_FILE, 'r') as f:
                    self.product_ids = json.load(f)
                # Validate dimension matches our expected dim
                if self.index.d != EMBEDDING_DIM:
                    print(f"[VectorStore] Index dimension mismatch ({self.index.d} vs {EMBEDDING_DIM}), ignoring stale index.")
                    self.index = None
                    self.product_ids = []
                    return
                print(f"[VectorStore] Loaded existing index with {len(self.product_ids)} items.")
                return
            except Exception as e:
                print(f"[VectorStore] Error loading index: {e}. Semantic scoring disabled.")
                self.index = None
                self.product_ids = []
        else:
            print("[VectorStore] No pre-built index found. Semantic scoring disabled (run build_index.py to enable).")
            self.index = None

    def search_similar(self, text: str, k: int = 5) -> Dict[str, float]:
        if not self.index or self.index.ntotal == 0:
            return {}
        emb = generate_embedding(text)
        if not np.any(emb):
            return {}
            
        D, I = self.index.search(emb.reshape(1, -1), k)
        # Returns a dict of {product_id: semantic_score}
        # D contains L2 distances. Smaller distance = higher score.
        # We normalize score to 0-1 range roughly.
        results = {}
        for i in range(len(I[0])):
            idx = I[0][i]
            dist = D[0][i]
            if idx < len(self.product_ids):
                # Simple normalization for L2 distance to a 0.0 - 1.0 score
                score = max(0.0, 1.0 - (dist / 10.0))
                results[self.product_ids[idx]] = score
                
        return results

import functools

# A simple cache for query scores to avoid repeated FAISS searches in a single request
@functools.lru_cache(maxsize=1000)
def _get_query_scores(query: str):
    vs = VectorStore.get_instance()
    return vs.search_similar(query, k=20)

def get_semantic_score(query: str, product_id: str) -> float:
    if not query:
        return 0.0
        
    scores = _get_query_scores(query)
    return scores.get(product_id, 0.0)
