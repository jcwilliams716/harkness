from agenticdiligence_socratic.agents.feedback_memory import save_feedback, get_recent_feedback

# Example feedback
save_feedback(
    agent_name="The Scientist",
    question="Should we invest in Tesla?",
    comment="Too shallow—needs quantitative projections and document references.",
    score=3
)

# Print most recent feedback
feedback = get_recent_feedback("The Scientist")
print("\nRecent feedback for The Scientist:")
for entry in feedback:
    print(f"- [{entry['timestamp']}] {entry['comment']} (Score: {entry['score']})")
