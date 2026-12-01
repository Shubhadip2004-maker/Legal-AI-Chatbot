"""Build the dataset, train and compare classifiers, save the best model.

Run:  python train.py
Outputs: data/dataset.csv, model/model.joblib, model/metrics.json
"""
import csv, json, random
from pathlib import Path
import joblib
from sklearn.pipeline import Pipeline, FeatureUnion
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.svm import LinearSVC
from nlp import Hybrid
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix

BASE = Path(__file__).parent
CONF_MIN = 0.35          # below this the chatbot asks the user to rephrase
TEST_SEEDS = {3, 6}      # seed sentences (per topic) held out for testing

SEEDS = {
"deposit": ["my landlord is not returning my security deposit", "owner refused to give back deposit after i vacated", "how to get my rent deposit refund from the house owner", "landlord deducted too much from my advance money", "i left the flat a month ago and the deposit is still with the landlord", "can the owner keep my security deposit for painting charges", "tenant deposit not refunded what legal action can i take", "makan malik kiraya deposit wapas nahi de raha"],
"evict": ["my landlord asked me to vacate the house in two days", "owner locked the room and threw me out", "can a landlord evict a tenant without notice", "i received an eviction notice from my house owner", "landlord is increasing the rent suddenly and threatening to remove me", "the owner cut my electricity and water to force me to leave", "how much notice must a landlord give before asking a tenant to leave", "makan malik mujhe ghar khali karne ko bol raha hai"],
"refund": ["i bought a faulty phone and the shop refuses to replace it", "the product i ordered online arrived damaged and the seller will not refund", "warranty claim rejected for a defective washing machine", "how to file a consumer complaint against a company", "shop says no refund after selling me a broken television", "company delivered the wrong item and is not responding to my emails", "poor service by a service centre after repeated repairs", "dukaan wale ne kharab saman diya aur paise wapas nahi kar raha"],
"cyber": ["someone cheated me on upi and took my money", "i got a fake otp call and lost money from my bank account", "scammer hacked my account and transferred funds", "i was blackmailed online with my private photos", "online shopping fraud where the website vanished after payment", "a stranger sent a phishing link and my bank balance became zero", "how to report cyber crime and get my money back", "fake job offer asked me to pay a registration fee and disappeared"],
"wages": ["my company has not paid my salary for two months", "employer is delaying my wages every month", "unpaid overtime and bonus from my employer", "boss deducted money from my salary without telling me", "factory owner refuses to pay pending dues to workers", "how to claim unpaid wages from a private company", "i resigned but the company is withholding my last month salary", "malik ne tankhwah nahi di do mahine se"],
"fired": ["i was terminated without any notice", "company fired me and refuses my experience letter", "can my employer dismiss me suddenly without reason", "how long is the notice period when i resign", "hr forced me to resign or be fired", "i was laid off and the full and final settlement is pending", "employer is not giving a relieving letter after resignation", "naukri se nikal diya bina notice ke"],
"divorce": ["i want a divorce from my husband", "how to get child custody after separation", "wife is demanding maintenance and alimony", "steps for mutual consent divorce in india", "my spouse left home and refuses to talk about the marriage", "how long does a contested divorce take", "how is alimony decided by the family court", "pati se talaq lena hai kya karna hoga"],
"dv": ["my in-laws harass me for dowry", "my husband beats me at home", "i am facing domestic violence and need protection", "mother in law torture and cruelty after marriage", "how to file a case for dowry harassment", "husband threatens me and throws me out of the house", "where can i get shelter if my husband hits me", "sasural wale dahej ke liye maarpeet karte hain"],
"fir": ["police refused to register my complaint", "my phone was stolen how to file an fir", "how to lodge a police complaint for theft", "what is a zero fir and where can it be filed", "someone threatened me and the police are not taking my report", "my bike was stolen and i need to register a case", "how to get a copy of the fir", "chori ho gayi thana complaint kaise likhwayein"],
"arrest": ["my brother was arrested how can he get bail", "what are my rights after arrest", "police detained me without telling me the reason", "how to apply for anticipatory bail", "can the police keep me in lockup for more than a day", "i have been summoned by the court as an accused what do i do", "do i get a free lawyer if i am arrested", "jail me band rishtedar ko bail kaise milegi"],
"title": ["how to verify land title before buying", "check encumbrance certificate for a flat purchase", "what documents should i check before buying a plot", "builder has not given the registered sale deed", "how do i confirm the seller really owns the property", "is the project registered with rera", "buying a second hand flat what legal checks are required", "zameen kharidne se pehle kaunse kagaz dekhne chahiye"],
"inherit": ["my father died without a will how do we divide property", "neighbour encroached on my boundary wall", "how to get a legal heir certificate", "brothers refuse to give my share in ancestral property", "how to write a valid will", "partition of joint family land among siblings", "someone has occupied part of my land illegally", "wasiyat ke bina jaidad ka batwara kaise hoga"],
}
PRE = ["", "", "hi, ", "please help, ", "sir, ", "urgent: ", "i need advice. "]
SUF = ["", "", "", " what should i do?", " please guide me.", " what are my rights?", " is this legal?"]

def typo(s, rng):
    w = s.split(); i = rng.randrange(len(w))
    if len(w[i]) > 4:
        j = rng.randrange(1, len(w[i]) - 2)
        w[i] = w[i][:j] + w[i][j + 1] + w[i][j] + w[i][j + 2:] if rng.random() < .5 else w[i][:j] + w[i][j + 1:]
    return " ".join(w)

FILL = ["my", "problem with", "help with", "about", "i have an issue with", "legal advice on", "regarding"]

def keyword_rows(rng, per_topic=60):
    """Weak supervision: short queries built from each topic's strongest keywords (train split only)."""
    kb = json.loads((BASE / "knowledge.json").read_text(encoding="utf-8"))
    rows = []
    for t in kb["topics"]:
        strong = [k[1:] for k in t["keywords"] if k.startswith("!")]
        for _ in range(per_topic):
            words = rng.sample(strong, min(len(strong), rng.choice([2, 2, 3])))
            rows.append((rng.choice(FILL) + " " + " ".join(words), t["id"], "train"))
    return rows

def build_dataset(seed=42):
    rng = random.Random(seed); rows = keyword_rows(random.Random(seed + 1))
    for label, seeds in SEEDS.items():
        for k, base in enumerate(seeds):
            variants = {base}
            for _ in range(11):
                s = rng.choice(PRE) + base + rng.choice(SUF)
                variants.add(typo(s, rng) if rng.random() < .4 else s)
            for v in sorted(variants):
                rows.append((v.strip(), label, "test" if k in TEST_SEEDS else "train"))
    return rows

def features():
    return FeatureUnion([("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
                         ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True))])

def main():
    (BASE / "data").mkdir(parents=True, exist_ok=True)
    rows = build_dataset()
    with open(BASE / "data" / "dataset.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["text", "label", "split"]); w.writerows(rows)
    tr = [r for r in rows if r[2] == "train"]; te = [r for r in rows if r[2] == "test"]
    Xtr, ytr = [r[0] for r in tr], [r[1] for r in tr]; Xte, yte = [r[0] for r in te], [r[1] for r in te]
    models = {"Multinomial Naive Bayes": MultinomialNB(alpha=0.1), "Linear SVM": LinearSVC(C=1.0),
              "Logistic Regression": LogisticRegression(C=20, max_iter=3000)}
    results, fitted = [], {}
    for name, clf in models.items():
        p = Pipeline([("features", features()), ("clf", clf)]).fit(Xtr, ytr)
        pred = p.predict(Xte); fitted[name] = p
        results.append({"model": name, "accuracy": round(100 * accuracy_score(yte, pred), 1),
                        "macro_f1": round(100 * f1_score(yte, pred, average="macro"), 1)})
    best = fitted["Logistic Regression"]
    kb = json.loads((BASE / "knowledge.json").read_text(encoding="utf-8"))
    hyb = Hybrid(best, kb["topics"]); classes = sorted(hyb.ids)
    preds = [max(d.items(), key=lambda kv: kv[1]) for d in (hyb.predict(x) for x in Xte)]
    top = [p[0] for p in preds]; conf = [p[1] for p in preds]
    results.append({"model": "Hybrid (Logistic Regression + keywords)", "accuracy": round(100 * accuracy_score(yte, top), 1),
                    "macro_f1": round(100 * f1_score(yte, top, average="macro"), 1)})
    ans = [(t, y) for t, y, c in zip(top, yte, conf) if c >= CONF_MIN]
    cm = confusion_matrix(yte, top, labels=classes)
    metrics = {"n_train": len(tr), "n_test": len(te), "classes": classes, "models": results,
               "threshold": CONF_MIN, "answered_pct": round(100 * len(ans) / len(te), 1),
               "accuracy_when_answered": round(100 * sum(t == y for t, y in ans) / max(1, len(ans)), 1),
               "per_class_accuracy": {c: round(100 * cm[i, i] / max(1, cm[i].sum()), 1) for i, c in enumerate(classes)},
               "confusion_matrix": cm.tolist(),
               "note": "Held-out test uses seed questions the model never saw during training."}
    (BASE / "model").mkdir(exist_ok=True)
    joblib.dump(best, BASE / "model" / "model.joblib")
    (BASE / "model" / "metrics.json").write_text(json.dumps(metrics, indent=1))
    print(json.dumps({k: metrics[k] for k in ("n_train", "n_test", "models", "answered_pct", "accuracy_when_answered")}, indent=1))

if __name__ == "__main__":
    main()

