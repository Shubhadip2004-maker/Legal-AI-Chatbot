import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app as backend

SID = "test-session-0001"

class ApiTests(unittest.TestCase):
    def setUp(self): self.c = backend.app.test_client()
    def chat(self, msg, **kw): return self.c.post("/api/chat", json={"session_id": SID, "message": msg, **kw})

    def test_health(self): self.assertEqual(self.c.get("/api/health").get_json()["status"], "ok")
    def test_routes_to_right_topic(self):
        cases = {"my landlord is not returning my deposit": "deposit", "i got cheated on upi and lost money": "cyber",
                 "my employer has not paid my salary": "wages", "how do i file an fir": "fir"}
        for q, t in cases.items(): self.assertEqual(self.chat(q).get_json()["topic"]["id"], t, q)
    def test_typo(self): self.assertEqual(self.chat("my landlrod is not returnig my deposit").get_json()["topic"]["id"], "deposit")
    def test_followup(self):
        self.chat("my landlord is not returning my deposit")
        r = self.chat("What documents do I need?", followup="docs").get_json()
        self.assertEqual(r["type"], "followup")
    def test_validation(self):
        self.assertEqual(self.chat("   ").status_code, 400)
        self.assertEqual(self.chat("x" * 501).status_code, 400)
        self.assertEqual(self.c.post("/api/chat", json={"session_id": "bad", "message": "hi there"}).status_code, 400)
    def test_gibberish_is_unsure(self): self.assertEqual(self.chat("zzqx blorp wibble").get_json()["type"], "unsure")
    def test_safety(self): self.assertEqual(self.chat("i want to die").get_json()["type"], "safety")
    def test_db_creates_missing_storage(self):
        tmp = Path(tempfile.mkdtemp()) / "missing" / "chatbot.db"
        old_db = backend.DB
        try:
            backend.DB = tmp
            backend.ensure_storage()
            self.assertTrue(tmp.parent.exists())
            with backend.db() as c:
                self.assertEqual(c.execute("SELECT 1").fetchone()[0], 1)
        finally:
            backend.DB = old_db
    def test_feedback_and_history(self):
        mid = self.chat("how to get a legal heir certificate").get_json()["message_id"]
        self.assertTrue(self.c.post("/api/feedback", json={"message_id": mid, "helpful": True}).get_json()["ok"])
        self.assertGreater(len(self.c.get(f"/api/history?session_id={SID}").get_json()), 0)

if __name__ == "__main__":
    unittest.main()
