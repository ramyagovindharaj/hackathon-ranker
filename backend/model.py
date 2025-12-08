# model.py
from sentence_transformers import SentenceTransformer
import numpy as np

model = SentenceTransformer("all-MiniLM-L6-v2")

def encode_text(text):
    return model.encode(text)

def calculate_score(idea, abstract, extracted_text):
    combined = idea + " " + abstract + " " + extracted_text
    embedding = encode_text(combined)
    score = float(np.mean(embedding))   # simple scoring
    return score
