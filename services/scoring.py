def calculate_points(correct: bool, elapsed_seconds: float) -> int:
    """Calculate points based on correctness and speed."""
    if not correct:
        return 0
    if elapsed_seconds <= 5:
        return 100
    elif elapsed_seconds <= 15:
        return 75
    else:
        return 50


def check_answer(question: dict, submitted_answer) -> bool:
    """Check if the submitted answer is correct based on question type."""
    q_type = question["type"]
    correct = question["correct_answer"]

    if q_type == "open":
        # Case-insensitive string comparison, strip whitespace
        return str(submitted_answer).strip().lower() == str(correct).strip().lower()

    elif q_type == "true_false":
        # Normalize to boolean
        if isinstance(submitted_answer, str):
            submitted_answer = submitted_answer.lower() in ("true", "1", "yes")
        return bool(submitted_answer) == bool(correct)

    elif q_type == "mcq":
        # Compare indices
        try:
            return int(submitted_answer) == int(correct)
        except (ValueError, TypeError):
            return False

    return False
