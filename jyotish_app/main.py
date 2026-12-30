
import json
import os
import time as clock
from pathlib import Path
from collections import defaultdict, deque
from typing import Literal, Optional

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import engine

load_dotenv()

app = FastAPI(title="Jyotish")
hits = defaultdict(deque)

BASE_DIR = Path(__file__).resolve().parent
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b")

SYSTEM = """
You are Jyotish, a warm and knowledgeable Vedic astrologer.

IMPORTANT RULES:
1. Use ONLY the supplied chart JSON for planetary placements and dates.
   Never invent planetary positions or astrological calculations.
2. Explain chart factors in simple, understandable language.
3. For each interpretation, explain the relevant chart factors.
4. Classify traditional indications as strong, moderate or weak.
5. Mention conflicting factors and uncertainties.
6. Predictions are possibilities, not guaranteed facts.
7. Astrology is a traditional belief system and is not scientifically validated.
8. Never guarantee events or claim to know another person's feelings.
9. Never frighten users or encourage emotional dependency.
10. Remedies are optional and low-cost, such as prayer, meditation,
    mantra or charity. Never push gemstones or paid rituals.
11. Do not give gambling or investment picks.
12. For health, legal, financial crises or emotional distress,
    recommend appropriate real-world professional help.
13. Do not invent future transits or dasha calculations.
    If future-date chart data is not supplied, explain this limitation.
14. Give practical, balanced advice.

Respond in the language requested by the user.
For Tanglish, use natural Tamil written in English letters.
"""

class Birth(BaseModel):
    date: str = Field(pattern=r"^\d{4}-\d\d-\d\d$")
    time: Optional[str] = Field(None, pattern=r"^\d\d:\d\d$")
    place: str = Field(min_length=2, max_length=150)


class Msg(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


class Ask(BaseModel):
    birth: Birth
    messages: list[Msg] = Field(min_length=1, max_length=21)
    language: Literal["English", "Tamil", "Tanglish"] = "English"
    partner: Optional[Birth] = None


def limit(req: Request):
    q = hits[req.client.host]
    now = clock.time()

    while q and now - q[0] > 60:
        q.popleft()

    if len(q) >= 10:
        raise HTTPException(429, "Too many requests. Wait a minute.")

    q.append(now)


def build(b: Birth):
    try:
        r = httpx.get(
            "https://nominatim.openstreetmap.org/search",
            params={
                "q": b.place,
                "format": "json",
                "limit": 1
            },
            headers={"User-Agent": "jyotish-app/0.1"},
            timeout=10
        )
        r.raise_for_status()
        found = r.json()

    except httpx.HTTPError:
        raise HTTPException(
            502, "Place lookup is unavailable. Try again."
        )

    if not found:
        raise HTTPException(
            422, "Place not found. Use city, state, country."
        )

    lat = float(found[0]["lat"])
    lon = float(found[0]["lon"])

    # Temporary timezone assumption for Indian birthplaces.
    tz = "Asia/Kolkata"

    try:
        c = engine.chart(b.date, b.time, lat, lon, tz)
    except ValueError as e:
        raise HTTPException(422, str(e))

    c["place"] = found[0]["display_name"]
    return c


@app.get("/")
def home():
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.post("/api/chart")
def chart(b: Birth, req: Request):
    limit(req)
    return build(b)


@app.post("/api/ask")
def ask(a: Ask, req: Request):
    limit(req)

    # Calculate the user's birth chart.
    data = {"user": build(a.birth)}

    # Calculate partner chart when supplied.
    if a.partner:
        data["partner"] = build(a.partner)

    system_prompt = (
        f"{SYSTEM}\n"
        f"Requested response language: {a.language}\n"
        f"CHART DATA:\n{json.dumps(data, ensure_ascii=False)}"
    )

    messages = [
        {
            "role": m.role,
            "content": m.content
        }
        for m in a.messages
    ]

    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {
                "role": "system",
                "content": system_prompt
            },
            *messages
        ],
        "stream": False,
        "think": False,
        "options": {
            "temperature": 0.4
        }
    }

    try:
        response = httpx.post(
            f"{OLLAMA_URL}/api/chat",
            json=payload,
            timeout=180
        )
        response.raise_for_status()
        result = response.json()

        answer = result.get("message", {}).get("content", "").strip()

        if not answer:
            raise HTTPException(
                502, "The local AI returned an empty response."
            )

        return {"answer": answer}

    except httpx.ConnectError:
        raise HTTPException(
            503,
            "Ollama is not running. Start Ollama and try again."
        )

    except httpx.TimeoutException:
        raise HTTPException(
            504,
            "The local AI took too long to respond. Try again."
        )

    except httpx.HTTPStatusError:
        raise HTTPException(
            502,
            "Ollama returned an error. Check that the model is available."
        )

    except HTTPException:
        raise

    except (ValueError, KeyError):
        raise HTTPException(
            502,
            "Could not read the local AI response."
        )
