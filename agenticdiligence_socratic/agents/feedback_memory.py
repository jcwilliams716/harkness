import os
import json
from datetime import datetime

FEEDBACK_DIR = "feedback_logs"
os.makedirs(FEEDBACK_DIR, exist_ok=True)

def save_feedback(agent_name, question, comment, score):
    log_entry = {
        "agent": agent_name,
        "question": question,
        "comment": comment,
        "score": score,
        "timestamp": datetime.now().isoformat()
    }
    filepath = os.path.join(FEEDBACK_DIR, f"{agent_name}.jsonl")
    with open(filepath, "a") as f:
        f.write(json.dumps(log_entry) + "\n")

def get_recent_feedback(agent_name, n=5):
    filepath = os.path.join(FEEDBACK_DIR, f"{agent_name}.jsonl")
    if not os.path.exists(filepath):
        return []
    with open(filepath, "r") as f:
        lines = f.readlines()[-n:]
    return [json.loads(line) for line in lines]
