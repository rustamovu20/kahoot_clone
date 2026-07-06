from fastapi import APIRouter, HTTPException, Response
from models.schemas import JoinRoomRequest, AnswerRequest
from services import redis_service as rs
from services.scoring import check_answer, calculate_points

router = APIRouter()

# Rate limiting: track answer counts per player per question
_answer_counts: dict = {}  # In-memory for bonus X-RateLimit headers


@router.post("/rooms/{code}/join", status_code=200)
def join_room(code: str, body: JoinRoomRequest):
    """Player joins the room."""
    room = rs.get_room(code)
    if not room:
        raise HTTPException(404, "Room not found")
    if room["status"] == "finished":
        raise HTTPException(400, "Game is already finished")
    if room["status"] == "active":
        raise HTTPException(400, "Game is already in progress")

    if rs.player_exists(code, body.player_name):
        raise HTTPException(409, f"Player '{body.player_name}' already in room")

    rs.add_player(code, body.player_name)
    rs.init_player_score(code, body.player_name)
    players = rs.get_players(code)
    return {"message": f"Welcome {body.player_name}!", "players": players}


@router.post("/rooms/{code}/start")
def start_game(code: str):
    """Host starts the game."""
    room = rs.get_room(code)
    if not room:
        raise HTTPException(404, "Room not found")
    if room["status"] != "waiting":
        raise HTTPException(400, f"Room is already '{room['status']}'")
    if rs.count_questions(code) < 1:
        raise HTTPException(400, "Need at least 1 question to start the game")

    rs.set_room_status(code, "active")
    rs.set_current_question_index(code, 0)
    return {"message": "Game started!", "status": "active"}


@router.get("/rooms/{code}/current-question")
def current_question(code: str):
    """Get the current active question (without revealing the correct answer)."""
    room = rs.get_room(code)
    if not room:
        raise HTTPException(404, "Room not found")
    if room["status"] != "active":
        raise HTTPException(400, "Game is not active")

    index = rs.get_current_question_index(code)
    questions = rs.get_all_questions(code)

    if index is None or index >= len(questions):
        raise HTTPException(404, "No current question")

    q = questions[index]
    total = len(questions)

    # Return question without the correct answer
    safe_q = {
        "id": q["id"],
        "type": q["type"],
        "question": q["question"],
        "question_number": index + 1,
        "total_questions": total,
    }
    if "options" in q:
        safe_q["options"] = q["options"]

    return safe_q


@router.post("/rooms/{code}/answer")
def submit_answer(code: str, body: AnswerRequest, response: Response):
    """Player submits an answer."""
    room = rs.get_room(code)
    if not room:
        raise HTTPException(404, "Room not found")
    if room["status"] != "active":
        raise HTTPException(400, "Game is not active")

    index = rs.get_current_question_index(code)
    questions = rs.get_all_questions(code)

    if index is None or index >= len(questions):
        raise HTTPException(400, "No active question")

    if not rs.player_exists(code, body.player_name):
        raise HTTPException(403, "You are not in this room. Join first.")

    current_q = questions[index]
    qid = current_q["id"]

    # Check if player already answered this question
    if rs.has_answered(code, qid, body.player_name):
        raise HTTPException(409, "You already answered this question")

    rs.mark_answered(code, qid, body.player_name)

    # Track for rate limit header (BONUS)
    rate_key = f"{code}:{qid}:{body.player_name}"
    _answer_counts[rate_key] = _answer_counts.get(rate_key, 0) + 1

    # Check correctness and award points
    is_correct = check_answer(current_q, body.answer)
    points = calculate_points(is_correct, body.elapsed_seconds)

    if points > 0:
        rs.add_score(code, body.player_name, points)

    current_score = rs.get_player_score(code, body.player_name)

    # BONUS: X-RateLimit headers
    response.headers["X-RateLimit-Limit"] = "1"
    response.headers["X-RateLimit-Remaining"] = "0"
    response.headers["X-RateLimit-Reset"] = "next-question"

    return {
        "correct": is_correct,
        "points_earned": points,
        "total_score": int(current_score),
        "elapsed_seconds": body.elapsed_seconds,
    }


@router.get("/rooms/{code}/leaderboard")
def get_leaderboard(code: str):
    """Get current scores sorted by rank."""
    if not rs.room_exists(code):
        raise HTTPException(404, "Room not found")
    board = rs.get_leaderboard(code)
    status = rs.get_room_status(code)
    return {"leaderboard": board, "status": status}


@router.post("/rooms/{code}/next")
def next_question(code: str):
    """Host moves to the next question."""
    room = rs.get_room(code)
    if not room:
        raise HTTPException(404, "Room not found")
    if room["status"] != "active":
        raise HTTPException(400, "Game is not active")

    index = rs.get_current_question_index(code)
    questions = rs.get_all_questions(code)
    total = len(questions)

    next_index = (index or 0) + 1

    if next_index >= total:
        # Game over
        rs.set_room_status(code, "finished")
        board = rs.get_leaderboard(code)
        return {
            "message": "Game over!",
            "status": "finished",
            "final_leaderboard": board,
        }

    rs.set_current_question_index(code, next_index)
    return {
        "message": f"Moving to question {next_index + 1}",
        "question_number": next_index + 1,
        "total_questions": total,
    }
