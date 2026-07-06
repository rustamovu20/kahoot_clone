from pydantic import BaseModel, field_validator
from typing import Optional, List, Union, Literal, Any


class CreateRoomRequest(BaseModel):
    topic: str
    host_name: str


class JoinRoomRequest(BaseModel):
    player_name: str


class AnswerRequest(BaseModel):
    player_name: str
    answer: Any  # Can be str, bool, or int depending on question type
    elapsed_seconds: float  # Time taken to answer in seconds


# Question schemas
class OpenQuestion(BaseModel):
    type: Literal["open"]
    question: str
    correct_answer: str


class TrueFalseQuestion(BaseModel):
    type: Literal["true_false"]
    question: str
    correct_answer: bool


class MCQQuestion(BaseModel):
    type: Literal["mcq"]
    question: str
    options: List[str]
    correct_answer: int


class AddQuestionRequest(BaseModel):
    type: str
    question: str
    correct_answer: Union[str, bool, int]
    options: Optional[List[str]] = None

    @field_validator("type")
    @classmethod
    def validate_type(cls, v):
        if v not in ("open", "true_false", "mcq"):
            raise ValueError("type must be one of: open, true_false, mcq")
        return v
