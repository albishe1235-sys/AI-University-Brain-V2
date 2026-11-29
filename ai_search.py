from sentence_transformers import SentenceTransformer, util

_model = None


def get_model():
    global _model

    if _model is None:
        _model = SentenceTransformer(
            "paraphrase-multilingual-MiniLM-L12-v2"
        )

    return _model


def split_text(text, chunk_size=500, overlap=80):
    chunks = []
    start = 0

    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        start += chunk_size - overlap

    return chunks


def search_text(question, lecture_text, top_k=3):
    model = get_model()

    chunks = split_text(lecture_text)

    if not chunks:
        return []

    question_embedding = model.encode(
        question,
        convert_to_tensor=True
    )

    chunk_embeddings = model.encode(
        chunks,
        convert_to_tensor=True
    )

    scores = util.cos_sim(
        question_embedding,
        chunk_embeddings
    )[0]

    best_results = scores.argsort(
        descending=True
    )[:top_k]

    results = []

    for index in best_results:
        results.append({
            "text": chunks[index],
            "score": float(scores[index])
        })

    return results
