import json, os, time as clock
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Literal, Optional
import httpx
from functools import lru_cache
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from timezonefinder import TimezoneFinder
import engine

load_dotenv()
app=FastAPI(title="Jyotish"); tzf=TimezoneFinder(); hits=defaultdict(deque)

SYSTEM="""You are a warm, experienced Vedic astrologer. Use ONLY the chart JSON for placements and dates; never invent any.
For each point give the chart factors, label it strong, moderate or weak traditional indication, note conflicting factors,
and give practical steps. Predictions are possibilities, not facts; astrology is not scientifically validated.
Never guarantee events, claim to know another person's feelings, or frighten. Remedies are optional and low-cost
(prayer, mantra, meditation, charity); never push gemstones or paid rituals. No gambling or investment picks.
For health, legal, money crises or distress, point to real professional help. Monthly transit claims beyond the
supplied snapshot are not calculated, so say so. Ask a follow-up question when something essential is missing."""

class Birth(BaseModel):
    date:str=Field(pattern=r"^\d{4}-\d\d-\d\d$")
    time:Optional[str]=Field(None,pattern=r"^\d\d:\d\d$")
    place:str=Field(min_length=2,max_length=150)

class Msg(BaseModel):
    role:Literal["user","assistant"]
    content:str=Field(max_length=8000)

class Ask(BaseModel):
    birth:Birth
    messages:list[Msg]=Field(min_length=1,max_length=21)
    language:Literal["English","Tamil","Tanglish"]="English"
    partner:Optional[Birth]=None

def limit(req:Request):
    q=hits[req.client.host]; now=clock.time()
    while q and now-q[0]>60: q.popleft()
    if len(q)>=10: raise HTTPException(429,"Too many requests. Wait a minute.")
    q.append(now)
@lru_cache(maxsize=512)
def month_snapshot(birth_date, birth_time, lat, lon, tz, year, month):
    c = engine.chart(
        birth_date,
        birth_time,
        lat,
        lon,
        tz,
        datetime(year, month, 1, tzinfo=timezone.utc)
    )

    return {
        "date": c["as_of"],
        "dasha": c.get("dasha", {}).get("current"),
        "transits": {
            n: c["transits"][n]["sign"]
            for n in ("Jupiter", "Saturn", "Mars", "Venus", "Rahu")
        }
    }


def build(b:Birth):
    try:
        parts = [p.strip() for p in b.place.split(",") if p.strip()]
        place_query = ", ".join(parts[:2])

        if len(parts) > 1 and parts[1].lower() == "tamilnadu":
            place_query = parts[0] + ", Tamil Nadu"

        params = {
            "name": place_query,
            "count": 10,
            "language": "en",
            "format": "json"
        }

        if "india" in b.place.lower():
            params["countryCode"] = "IN"

        r = httpx.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params=params,
            timeout=15
        )
        r.raise_for_status()
        found = r.json().get("results", [])

    except httpx.HTTPError as e:
        print(f"GEOCODING ERROR: {type(e).__name__}: {e}", flush=True)
        raise HTTPException(502, "Place lookup is unavailable. Try again.")

    if not found:
        raise HTTPException(422, "Place not found. Use city, state, country.")

    loc = found[0]
    lat = float(loc["latitude"])
    lon = float(loc["longitude"])

    timezone = loc.get("timezone") or tzf.timezone_at(lat=lat, lng=lon)

    if not timezone:
        raise HTTPException(422, "Could not determine the birthplace timezone.")

    try:
        c = engine.chart(b.date, b.time, lat, lon, timezone)
    except ValueError as e:
        raise HTTPException(422, str(e))

    c["place"] = ", ".join(
        x for x in [loc.get("name"), loc.get("admin1"), loc.get("country")] if x
    )
    c["lat"], c["lon"] = lat, lon
    return c

    if not found: raise HTTPException(422,"Place not found. Use city, state, country.")
    lat,lon=float(found[0]["lat"]),float(found[0]["lon"])
    try: c=engine.chart(b.date,b.time,lat,lon,tzf.timezone_at(lat=lat,lng=lon))
    except ValueError as e: raise HTTPException(422,str(e))
    c["place"]=found[0]["display_name"]; c["lat"],c["lon"]=lat,lon
    return c

@app.get("/")
def home(): return FileResponse("static/index.html")

@app.post("/api/chart")
def chart(b:Birth,req:Request):
    limit(req); return build(b)

@app.post("/api/ask")
def ask(a:Ask,req:Request):
    limit(req)
    base=os.getenv("OLLAMA_URL","http://localhost:11434").rstrip("/")
    token=os.getenv("OLLAMA_PROXY_TOKEN","")
    headers={"Authorization":f"Bearer {token}"} if token else {}
    model=os.getenv("OLLAMA_MODEL")

    try:
        if not model:
            names=[
                x["name"]
                for x in httpx.get(
                    base+"/api/tags",
                    headers=headers,
                    timeout=10
                ).json()["models"]
                if "embed" not in x["name"]
            ]
            if not names:
                raise HTTPException(
                    503,
                    "Ollama has no chat model. Run: ollama pull llama3.2"
                )
            model=names[0]

        data={"user":build(a.birth)}
        if a.partner:
            data["partner"]=build(a.partner)

        u=data["user"]
        months=[]

        if "dasha" in u:
            u["dasha"].pop("mahadashas")

        today=datetime.now(timezone.utc)

        for i in range(1,13):
            y,mo=divmod(today.month-1+i,12)
            months.append(
                month_snapshot(
                    a.birth.date,
                    a.birth.time,
                    u["lat"],
                    u["lon"],
                    u["assumptions"]["timezone"],
                    today.year+y,
                    mo+1
                )
            )

        system=(
            f"{SYSTEM}\n"
            f"Answer the person's actual question first. Reply in {a.language}.\n"
            f"CHART:{json.dumps(data,separators=(',',':'))}\n"
            f"NEXT_12_MONTHS:{json.dumps(months,separators=(',',':'))}"
        )

        r=httpx.post(
            base+"/api/chat",
            headers=headers,
            timeout=600,
            json={
                "model":model,
                "stream":False,
                "keep_alive":"30m",
                "options":{
                    "num_ctx":4096,
                    "num_predict":700
                },
                "messages":[
                    {"role":"system","content":system}
                ]+[x.model_dump() for x in a.messages[-7:]]
            }
        )

        if r.status_code!=200:
            raise HTTPException(502,f"Ollama error: {r.text[:200]}")

        return {"answer":r.json()["message"]["content"]}

    except httpx.TimeoutException:
        raise HTTPException(504,"Ollama took too long. Try a smaller model.")
    except httpx.HTTPError:
        raise HTTPException(502,"Cannot reach Ollama proxy. Check the tunnel and Ollama.")
