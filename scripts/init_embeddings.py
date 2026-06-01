import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from engines.embedding_engine import VectorStore

if __name__ == "__main__":
    print("Initializing FAISS VectorStore...")
    vs = VectorStore.get_instance()
    print("Done.")
