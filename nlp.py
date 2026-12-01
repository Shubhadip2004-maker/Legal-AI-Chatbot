"""Shared text utilities: typo-tolerant keyword scoring and the hybrid (ML + keywords) classifier."""
import re

def stem(w):
    return re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 4 else w

def norm(s):
    return " ".join(stem(w) for w in re.sub(r"[^a-z0-9 ]+", " ", s.lower()).split())

def near(a, b):
    """True if words are equal or differ by one letter (words of 5+ letters only)."""
    if a == b: return True
    if len(a) < 5 or abs(len(a) - len(b)) > 1: return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]: i += 1
    if len(a) == len(b): return a[i + 1:] == b[i + 1:]
    if len(a) > len(b): return a[i + 1:] == b[i:]
    return a[i:] == b[i + 1:]

class Hybrid:
    """Final probability = 50% trained Logistic Regression + 50% keyword evidence (when any keyword matches)."""
    def __init__(self, model, topics, ml_weight=0.5):
        self.model, self.w = model, ml_weight
        self.ids = [t["id"] for t in topics]
        self.kw = [[(2 if k.startswith("!") else 1, norm(k.lstrip("!"))) for k in t["keywords"]] for t in topics]
        self.col = {c: i for i, c in enumerate(model.classes_)}

    def keyword_scores(self, text):
        toks = norm(text).split(); n = " " + " ".join(toks) + " "; out = []
        for ks in self.kw:
            s = 0
            for w, t in ks:
                hit = (" " + t + " " in n) if " " in t else any(near(x, t) for x in toks)
                s += w if hit else 0
            out.append(s)
        return out

    def predict(self, text):
        ml = self.model.predict_proba([text])[0]
        ml = [ml[self.col[i]] for i in self.ids]
        ks = self.keyword_scores(text); tot = sum(ks)
        if not tot: return dict(zip(self.ids, ml))
        return {i: self.w * m + (1 - self.w) * k / tot for i, m, k in zip(self.ids, ml, ks)}
