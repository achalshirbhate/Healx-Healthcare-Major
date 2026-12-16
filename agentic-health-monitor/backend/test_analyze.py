import urllib.request, json

body = json.dumps({
    "name": "Test", "age": 45, "gender": "male",
    "symptoms": "severe chest pain radiating to left arm with sweating",
    "duration": "30 minutes", "severity": "severe"
}).encode()

req = urllib.request.Request(
    "http://localhost:8000/analyze-symptoms",
    data=body, method="POST",
    headers={"Content-Type": "application/json"}
)
req.timeout = 60
try:
    with urllib.request.urlopen(req) as r:
        d = json.loads(r.read())
        print("POST /analyze-symptoms: PASS")
        print("  summary:   ", d["symptom_summary"][:100])
        print("  follow_up: ", d["follow_up_needed"])
        print("  questions: ", len(d["follow_up_questions"]))
        print("  rag_chunks:", len(d["relevant_knowledge"]))
        if d["relevant_knowledge"]:
            c = d["relevant_knowledge"][0]
            print("  top chunk: ", c["source"], "score=", c["score"])
            print("  text:      ", c["text"][:80])
        else:
            print("  WARNING: 0 RAG chunks returned")
except Exception as e:
    body_txt = ""
    if hasattr(e, "read"):
        body_txt = e.read().decode()
    print("FAIL:", e, body_txt)
