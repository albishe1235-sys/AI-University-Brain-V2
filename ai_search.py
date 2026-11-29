import re


def search_text(question, lecture_text, top_k=1):
    text = lecture_text.replace("\r", "")
    lines = [line.strip() for line in text.split("\n") if line.strip()]

    question_words = set(re.findall(r'\w+', question.lower()))
    results = []

    for i, line in enumerate(lines):
        words = set(re.findall(r'\w+', line.lower()))
        if question_words and len(question_words & words) / len(question_words) >= 0.5:
            block = lines[i:i+6]
            results.append({
                "text": "\n".join(block),
                "score": 1.0
            })

    return results[:top_k]
