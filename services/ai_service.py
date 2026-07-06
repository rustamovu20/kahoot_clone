import os
import json
import re
import httpx
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
AI_PROVIDER = os.getenv("AI_PROVIDER", "claude")  # "claude" or "openai"


def build_prompt(topic: str) -> str:
    return f"""Generate exactly 10 quiz questions about the topic: "{topic}".

You must return ONLY valid JSON — no extra text, no markdown, no explanations.

Create a mix of all three question types:
- At least 3 open answer questions
- At least 3 true/false questions
- At least 3 multiple choice questions (MCQ)

Use these EXACT JSON schemas:

Open answer:
{{"type": "open", "question": "...", "correct_answer": "..."}}

True/False:
{{"type": "true_false", "question": "...", "correct_answer": true_or_false}}

MCQ (correct_answer is the 0-based index of the correct option):
{{"type": "mcq", "question": "...", "options": ["A", "B", "C", "D"], "correct_answer": 0}}

Return a JSON array of exactly 10 question objects. Nothing else."""


def parse_ai_response(response_text: str) -> list:
    """Strip markdown fences and parse JSON."""
    clean = re.sub(r"```json|```", "", response_text).strip()
    questions = json.loads(clean)
    if not isinstance(questions, list):
        raise ValueError("AI did not return a JSON array")
    return questions


async def generate_questions_claude(topic: str) -> list:
    prompt = build_prompt(topic)
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 2000,
                "messages": [{"role": "user", "content": prompt}],
            },
        )
        response.raise_for_status()
        data = response.json()
        text = data["content"][0]["text"]
        return parse_ai_response(text)


async def generate_questions_openai(topic: str) -> list:
    prompt = build_prompt(topic)
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {OPENAI_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 2000,
            },
        )
        response.raise_for_status()
        data = response.json()
        text = data["choices"][0]["message"]["content"]
        return parse_ai_response(text)


async def generate_questions(topic: str) -> list:
    """Generate questions using configured AI provider."""
    if AI_PROVIDER == "openai":
        return await generate_questions_openai(topic)
    return await generate_questions_claude(topic)
