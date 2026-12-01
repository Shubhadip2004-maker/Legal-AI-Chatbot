# Smart Legal Advice Chatbot

A web chatbot that gives plain-language, general legal information (Indian context) for six areas:
tenancy, consumer, family, employment, criminal and property matters.

**Stack:** Python, Flask (REST API), scikit-learn (TF-IDF + Logistic Regression), SQLite, HTML/CSS/JavaScript.

## Run in VS Code
1. Open this folder in VS Code and open a terminal (Terminal, then New Terminal).
2. Create a virtual environment and install packages:
   - Windows: `python -m venv venv` then `venv\Scripts\activate`
   - Mac/Linux: `python3 -m venv venv` then `source venv/bin/activate`
   - then `pip install -r requirements.txt`
3. Train the model (it also runs automatically on first start): `python train.py`
4. Start the server: `python app.py`
5. Open http://127.0.0.1:5000 in your browser.
6. Run the tests: `python -m unittest tests.test_api`

## How it works
1. The browser sends the question to `POST /api/chat`.
2. The server scores it with a **hybrid classifier**: a Logistic Regression model on word and character TF-IDF features (tolerates typos), combined with typo-tolerant keyword matching (`nlp.py`).
3. If confidence is at least 35%, it returns the matching answer from `knowledge.json`. Otherwise it asks the user to rephrase.
4. Every message and feedback vote is stored in SQLite (`data/chatbot.db`), so chats survive a page reload and follow-up questions such as "How long will it take?" use the last topic.
5. Safety rules show emergency numbers for danger or self-harm messages.

## Files
| File | Purpose |
|---|---|
| `app.py` | Flask API, SQLite storage, validation, rate limiting |
| `nlp.py` | Text normalising and the hybrid classifier |
| `train.py` | Builds `data/dataset.csv`, trains and compares 3 models, saves `model/` |
| `knowledge.json` | Legal topics, steps, helplines, follow-up answers |
| `static/` | Frontend (`index.html`, `style.css`, `app.js`) |
| `tests/test_api.py` | Automated API tests |

## API
| Method and path | Purpose |
|---|---|
| `POST /api/chat` | `{session_id, message, followup?}` returns an answer |
| `POST /api/topic` | `{session_id, topic_id}` returns a chosen topic |
| `POST /api/feedback` | `{message_id, helpful}` stores a vote |
| `GET /api/history?session_id=` | Past messages |
| `GET /api/topics`, `/api/metrics`, `/api/stats`, `/api/health` | Topics, model scores, usage counts, status |

## Important notes
- **Training data is small and partly generated.** `train.py` holds 96 hand-written questions (8 per topic), expands them with prefixes, suffixes and typos, and adds keyword-based examples. Two whole seed sentences per topic are held out for testing, so scores in `model/metrics.json` are realistic, not inflated. A real dataset of user questions would improve accuracy.
- Content is **general information, not legal advice**. Have a lawyer review `knowledge.json` before real use, and keep it updated as laws change.
- To add a topic: add it to `knowledge.json` (with keywords), add seed questions to `SEEDS` in `train.py`, then run `python train.py`.
