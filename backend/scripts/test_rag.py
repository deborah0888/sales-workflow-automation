import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
sys.path.append(BASE_DIR)
from app.rag.retriever import retrieve_context

question = "What benefits does the Enterprise plan provide?"

print()

print("QUESTION")
print(question)

print()

print("RETRIEVED CONTEXT")

print(retrieve_context(question))