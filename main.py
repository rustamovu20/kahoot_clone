from fastapi import FastAPI
from routers import rooms, game

app = FastAPI(
    title="AI-Powered Kahoot Clone",
    description="Real-time quiz application with AI-generated questions",
    version="1.0.0"
)

app.include_router(rooms.router, tags=["Rooms & Questions"])
app.include_router(game.router, tags=["Game"])


@app.get("/")
def root():
    return {"message": "AI Kahoot Clone API is running!"}
