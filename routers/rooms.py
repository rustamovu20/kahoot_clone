import random
import string
from fastapi import APIRouter, HTTPException, Depends
from models.schemas import CreateRoomRequest, AddQuestionRequest
from services import redis_service as rs
from services.ai_service import generate_questions

router = APIRouter()


def generate_room_code() -> str:
    return "".join(random.choices(string.ascii_uppercase, k=6))


def require_waiting(code: str):
    """Dependency: ensure room is in 'waiting' status."""
    status = rs.get_room_status(code)
    if status is None:
        raise HTTPException(404, "Room not found")
    if status != "waiting":
        raise HTTPException(403, "Game already started — editing is not allowed")


# ---------- Room endpoints ----------

@router.post("/rooms", status_code=201)
async def create_room(body: CreateRoomRequest):
    """Create a new room. Triggers AI question generation."""
    code = generate_room_code()
    while rs.room_exists(code):
        code = generate_room_code()

    # Check topic cache first (BONUS: caching)
    cached = rs.get_cached_topic(body.topic)
    if cached:
        questions_raw = cached
        source = "cache"
    else:
        try:
            questions_raw = await generate_questions(body.topic)
        except Exception as e:
            raise HTTPException(502, f"AI generation failed: {str(e)}")
        rs.cache_topic(body.topic, questions_raw)
        source = "ai"

    room = rs.create_room(code, body.host_name, body.topic)
    rs.save_questions(code, questions_raw)

    # Initialize leaderboard entry for host (optional, not required)
    return {
        "code": code,
        "room": room,
        "questions_generated": len(questions_raw),
        "source": source,
    }


@router.get("/rooms/{code}")
def get_room(code: str):
    """Get room info and status."""
    room = rs.get_room(code)
    if not room:
        raise HTTPException(404, "Room not found")
    players = rs.get_players(code)
    return {**room, "players": players, "question_count": rs.count_questions(code)}


# ---------- Question endpoints ----------

@router.get("/rooms/{code}/questions")
def get_questions(code: str):
    """Get all questions for the room."""
    if not rs.room_exists(code):
        raise HTTPException(404, "Room not found")
    questions = rs.get_all_questions(code)
    return {"questions": questions, "count": len(questions)}


@router.post("/rooms/{code}/questions", status_code=201)
def add_question(code: str, body: AddQuestionRequest, _=Depends(require_waiting)):
    """Add a new question manually (only before game starts)."""
    if body.type == "mcq":
        if not body.options or len(body.options) != 4:
            raise HTTPException(400, "MCQ questions require exactly 4 options")
        if not isinstance(body.correct_answer, int) or not (0 <= body.correct_answer <= 3):
            raise HTTPException(400, "MCQ correct_answer must be an integer 0-3")

    qid = rs.add_question(code, body.model_dump())
    return {"id": qid, "message": "Question added"}


@router.put("/rooms/{code}/questions/{qid}")
def edit_question(code: str, qid: str, body: AddQuestionRequest, _=Depends(require_waiting)):
    """Edit an existing question (only before game starts)."""
    q = rs.get_question_by_id(code, qid)
    if not q:
        raise HTTPException(404, "Question not found")
    updated = rs.update_question(code, qid, body.model_dump(exclude_none=True))
    if not updated:
        raise HTTPException(404, "Question not found")
    return {"message": "Question updated"}


@router.delete("/rooms/{code}/questions/{qid}", status_code=204)
def delete_question(code: str, qid: str, _=Depends(require_waiting)):
    """Delete a question (only before game starts)."""
    deleted = rs.delete_question(code, qid)
    if not deleted:
        raise HTTPException(404, "Question not found")
