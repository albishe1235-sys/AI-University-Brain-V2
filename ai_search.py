import re


def split_sentences(text):
    return re.split(r'(?<=[.!?])\s+', text.strip())


def search_text(question, lecture_text, top_k=3):
    sentences = split_sentences(lecture_text)

    question_words = set(re.findall(r'\b\w+\b', question.lower()))

    results = []

    for sentence in sentences:
        sentence_words = set(re.findall(r'\b\w+\b', sentence.lower()))

        if not sentence_words:
            continue

        common = question_words.intersection(sentence_words)
        score = len(common) / len(question_words) if question_words else 0

        if score >= 0.3:
            results.append({
                "text": sentence,
                "score": score
            })

    results.sort(key=lambda item: item["score"], reverse=True)

    return results[:top_k]
