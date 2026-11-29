import re


def normalize(text):
    text = text.lower()
    text = re.sub(r'[^a-z0-9\s]', ' ', text)
    return set(text.split())


def search_text(question, lecture_text, top_k=1):
    lines = lecture_text.splitlines()
    question_words = normalize(question)

    results = []

    for i, line in enumerate(lines):
        line_words = normalize(line)

        if not question_words:
            continue

        score = len(question_words & line_words) / len(question_words)

        if score >= 0.4:
            block = "\n".join(lines[i:i+12]).strip()

            results.append({
                "text": block,
                "score": score
            })

    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:top_k]
