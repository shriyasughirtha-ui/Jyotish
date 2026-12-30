"""Sidereal (Lahiri) chart maths. Whole-sign houses, mean node. No LLM involved."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import swisseph as swe

SIGNS="Aries Taurus Gemini Cancer Leo Virgo Libra Scorpio Sagittarius Capricorn Aquarius Pisces".split()
NAKS=("Ashwini,Bharani,Krittika,Rohini,Mrigashira,Ardra,Punarvasu,Pushya,Ashlesha,Magha,Purva Phalguni,"
"Uttara Phalguni,Hasta,Chitra,Swati,Vishakha,Anuradha,Jyeshtha,Mula,Purva Ashadha,Uttara Ashadha,Shravana,"
"Dhanishta,Shatabhisha,Purva Bhadrapada,Uttara Bhadrapada,Revati").split(",")
LORDS="Ketu Venus Sun Moon Mars Rahu Jupiter Saturn Mercury".split()
YEARS=[7,20,6,10,7,18,16,19,17]
BODIES={"Sun":swe.SUN,"Moon":swe.MOON,"Mars":swe.MARS,"Mercury":swe.MERCURY,"Jupiter":swe.JUPITER,
"Venus":swe.VENUS,"Saturn":swe.SATURN,"Rahu":swe.MEAN_NODE}
EXALT={"Sun":0,"Moon":1,"Mars":9,"Mercury":5,"Jupiter":3,"Venus":11,"Saturn":6}

def to_utc(date,time,tz):
    naive=datetime.fromisoformat(f"{date}T{time}")
    z=ZoneInfo(tz); local=naive.replace(tzinfo=z); utc=local.astimezone(timezone.utc)
    if utc.astimezone(z).replace(tzinfo=None)!=naive:
        raise ValueError("That clock time did not exist there (daylight-saving jump).")
    notes=[]
    if local.replace(fold=1).utcoffset()!=local.utcoffset():
        notes.append("Clock time occurred twice (daylight saving); the earlier one was used.")
    return utc,notes

def jd(dt): return swe.julday(dt.year,dt.month,dt.day,dt.hour+dt.minute/60+dt.second/3600)

def positions(when):
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    out={}
    for n,b in BODIES.items():
        x=swe.calc_ut(jd(when),b,swe.FLG_SWIEPH|swe.FLG_SIDEREAL|swe.FLG_SPEED)[0]
        out[n]=(x[0],x[3]<0)
    out["Ketu"]=((out["Rahu"][0]+180)%360,True)
    return out

def nak(lon):
    i=int(lon*27/360)
    return {"nakshatra":NAKS[i],"pada":int((lon*27/360-i)*4)+1,"lord":LORDS[i%9]}

def d9(lon): return SIGNS[int(lon*9/30)%12]
def d10(lon):
    s=int(lon//30); return SIGNS[(s+(8 if s%2 else 0)+int(lon%30//3))%12]

def describe(name,lon,retro,asc):
    s=int(lon//30); p={"sign":SIGNS[s],"degree":round(lon%30,2),"retrograde":retro,**nak(lon),"d9":d9(lon),"d10":d10(lon)}
    if asc is not None: p["house"]=(s-int(asc//30))%12+1
    if name in EXALT:
        p["dignity"]="exalted" if s==EXALT[name] else "debilitated" if s==(EXALT[name]+6)%12 else None
    return p

def split(lord,start,years):
    i=LORDS.index(lord)
    for k in range(9):
        j=(i+k)%9; y=years*YEARS[j]/120; end=start+timedelta(days=y*365.25)
        yield LORDS[j],start,end,y
        start=end

def dashas(moon,birth,now):
    f=moon*27/360; i=int(f)%9
    start=birth-timedelta(days=(f%1)*YEARS[i]*365.25)
    current,upcoming=[],[]
    mahas=list(split(LORDS[i],start,120))
    for m,ms,me,my in mahas:
        for a,as_,ae,ay in split(m,ms,my):
            if ae>now and as_<now+timedelta(days=5*365.25):
                upcoming.append({"maha":m,"antar":a,"from":str(as_.date()),"to":str(ae.date())})
            if as_<=now<ae:
                p=next(x for x in split(a,as_,ay) if x[1]<=now<x[2])
                current={"maha":m,"antar":a,"pratyantar":p[0],"pratyantar_ends":str(p[2].date())}
    return {"current":current,"next_5_years":upcoming,
            "mahadashas":[{"lord":m,"from":str(s.date()),"to":str(e.date())} for m,s,e,_ in mahas]}

def chart(date,time,lat,lon,tz,now=None):
    """time=None means unknown: no lagna, houses or dasha."""
    now=now or datetime.now(timezone.utc)
    known=time is not None
    utc,notes=to_utc(date,time or "12:00",tz)
    if utc>now: raise ValueError("Birth date is in the future.")
    pos=positions(utc); asc=None
    if known:
        if abs(lat)>66: notes.append("High latitude: treat the lagna with caution.")
        asc=swe.houses_ex(jd(utc),lat,lon,b"W",swe.FLG_SIDEREAL)[1][0]
    planets={n:describe(n,l,r,asc) for n,(l,r) in pos.items()}
    out={"assumptions":{"ayanamsa":"Lahiri","houses":"whole sign","node":"mean","timezone":tz,
         "utc":utc.isoformat(),"time_known":known},"notes":notes,"planets":planets,
         "moon_sign":planets["Moon"]["sign"]}
    conj={}
    for n,p in planets.items(): conj.setdefault(p["sign"],[]).append(n)
    out["conjunctions"]={s:v for s,v in conj.items() if len(v)>1}
    extra={"Mars":[4,8],"Jupiter":[5,9],"Saturn":[3,10]}
    out["aspects"]={n:[SIGNS[(SIGNS.index(planets[n]["sign"])+h-1)%12] for h in [7]+extra.get(n,[])]
                    for n in list(planets)[:7]}
    out["darakaraka"]=min(list(planets)[:7],key=lambda n:pos[n][0]%30)
    if known:
        out["lagna"]={"sign":SIGNS[int(asc//30)],"degree":round(asc%30,2),**nak(asc),"d9":d9(asc),"d10":d10(asc)}
        out["mars_dosha_from_lagna"]=planets["Mars"]["house"] in (1,2,4,7,8,12)
        out["dasha"]=dashas(pos["Moon"][0],utc,now)
    else:
        a,b=[positions(to_utc(date,t,tz)[0])["Moon"][0] for t in ("00:00","23:59")]
        notes.append("Birth time unknown: planets shown for noon; lagna, houses and dasha omitted.")
        if nak(a)["nakshatra"]!=nak(b)["nakshatra"]: notes.append("Moon's nakshatra changed that day, so it is uncertain.")
        if int(a//30)!=int(b//30): notes.append("Moon sign changed that day, so it is uncertain.")
    moon=SIGNS.index(out["moon_sign"])
    out["transits"]={}
    for n,(l,r) in positions(now).items():
        s=int(l//30); t={"sign":SIGNS[s],"retrograde":r,"house_from_moon":(s-moon)%12+1}
        if known: t["house_from_lagna"]=(s-int(asc//30))%12+1
        out["transits"][n]=t
    out["as_of"]=str(now.date())
    return out
