import json
import uuid
from config import get_redis

redis = get_redis()

ROOM_TTL = 3600        # 1 hour
TOPIC_CACHE_TTL = 86400  # 24 hours


# ---------- Room helpers ----------

def room_exists(code: str) -> bool:
    return redis.exists(f"room:{code}") == 1


def get_room(code: str) -> dict | None:
    data = redis.hgetall(f"room:{code}")
    return data if data else None


def create_room(code: str, host_name: str, topic: str) -> dict:
    import time
    room_data = {
        "code": code,
        "host_name": host_name,
        "topic": topic,
        "status": "waiting",
        "created_at": str(int(time.time())),
    }
    redis.hset(f"room:{code}", mapping=room_data)
    redis.expire(f"room:{code}", ROOM_TTL)
    return room_data


def get_room_status(code: str) -> str | None:
    return redis.hget(f"room:{code}", "status")


def set_room_status(code: str, status: str):
    redis.hset(f"room:{code}", "status", status)


# ---------- Question helpers ----------

def save_questions(code: str, questions: list) -> list[str]:
    """Save questions to Redis and return list of question IDs."""
    question_ids = []
    for q in questions:
        qid = str(uuid.uuid4())[:8]
        question_ids.append(qid)
        q_data = {
            "id": qid,
            "type": q["type"],
            "question": q["question"],
            "correct_answer": json.dumps(q["correct_answer"]),
        }
        if q.get("options"):
            q_data["options"] = json.dumps(q["options"])
        redis.hset(f"question:{code}:{qid}", mapping=q_data)
        redis.rpush(f"questions:{code}", qid)
    return question_ids


def get_all_questions(code: str) -> list[dict]:
    question_ids = redis.lrange(f"questions:{code}", 0, -1)
    questions = []
    for qid in question_ids:
        q = redis.hgetall(f"question:{code}:{qid}")
        if q:
            q["correct_answer"] = json.loads(q["correct_answer"])
            if "options" in q:
                q["options"] = json.loads(q["options"])
            questions.append(q)
    return questions


def get_question_by_id(code: str, qid: str) -> dict | None:
    q = redis.hgetall(f"question:{code}:{qid}")
    if not q:
        return None
    q["correct_answer"] = json.loads(q["correct_answer"])
    if "options" in q:
        q["options"] = json.loads(q["options"])
    return q


def add_question(code: str, question_data: dict) -> str:
    qid = str(uuid.uuid4())[:8]
    q_data = {
        "id": qid,
        "type": question_data["type"],
        "question": question_data["question"],
        "correct_answer": json.dumps(question_data["correct_answer"]),
    }
    if question_data.get("options"):
        q_data["options"] = json.dumps(question_data["options"])
    redis.hset(f"question:{code}:{qid}", mapping=q_data)
    redis.rpush(f"questions:{code}", qid)
    return qid


def update_question(code: str, qid: str, updates: dict) -> bool:
    if not redis.exists(f"question:{code}:{qid}"):
        return False
    mapped = {}
    if "question" in updates:
        mapped["question"] = updates["question"]
    if "type" in updates:
        mapped["type"] = updates["type"]
    if "correct_answer" in updates:
        mapped["correct_answer"] = json.dumps(updates["correct_answer"])
    if "options" in updates and updates["options"] is not None:
        mapped["options"] = json.dumps(updates["options"])
    if mapped:
        redis.hset(f"question:{code}:{qid}", mapping=mapped)
    return True


def delete_question(code: str, qid: str) -> bool:
    if not redis.exists(f"question:{code}:{qid}"):
        return False
    redis.delete(f"question:{code}:{qid}")
    redis.lrem(f"questions:{code}", 0, qid)
    return True


def count_questions(code: str) -> int:
    return redis.llen(f"questions:{code}")


# ---------- Player helpers ----------

def add_player(code: str, player_name: str) -> bool:
    return redis.sadd(f"players:{code}", player_name) == 1


def get_players(code: str) -> list[str]:
    return list(redis.smembers(f"players:{code}"))


def player_exists(code: str, player_name: str) -> bool:
    return redis.sismember(f"players:{code}", player_name)


# ---------- Leaderboard helpers ----------

def get_player_score(code: str, player_name: str) -> float:
    score = redis.zscore(f"leaderboard:{code}", player_name)
    return score if score is not None else 0.0


def add_score(code: str, player_name: str, points: float):
    redis.zincrby(f"leaderboard:{code}", points, player_name)


def init_player_score(code: str, player_name: str):
    """Add player to leaderboard with 0 if not already there."""
    if redis.zscore(f"leaderboard:{code}", player_name) is None:
        redis.zadd(f"leaderboard:{code}", {player_name: 0})


def get_leaderboard(code: str) -> list[dict]:
    entries = redis.zrevrange(f"leaderboard:{code}", 0, -1, withscores=True)
    return [{"player": name, "score": int(score)} for name, score in entries]


# ---------- Current question helpers ----------

def set_current_question_index(code: str, index: int):
    redis.set(f"current_q:{code}", index)


def get_current_question_index(code: str) -> int | None:
    val = redis.get(f"current_q:{code}")
    return int(val) if val is not None else None


# ---------- Topic cache helpers ----------

def get_cached_topic(topic: str) -> list | None:
    key = f"cache:topic:{topic.lower().strip()}"
    data = redis.get(key)
    if data:
        return json.loads(data)
    return None


def cache_topic(topic: str, questions: list):
    key = f"cache:topic:{topic.lower().strip()}"
    redis.set(key, json.dumps(questions), ex=TOPIC_CACHE_TTL)


# ---------- Answer tracking helpers ----------

def has_answered(code: str, qid: str, player_name: str) -> bool:
    return redis.sismember(f"answered:{code}:{qid}", player_name)


def mark_answered(code: str, qid: str, player_name: str):
    redis.sadd(f"answered:{code}:{qid}", player_name)
    redis.expire(f"answered:{code}:{qid}", ROOM_TTL)
