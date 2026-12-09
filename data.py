"""Free market data: S&P 500 list (Wikipedia) and daily bars (Yahoo Finance chart API). Stdlib only."""
import json, re, time, datetime, urllib.request, urllib.parse, http.cookiejar, concurrent.futures as cf
from zoneinfo import ZoneInfo
UA={"User-Agent":"Mozilla/5.0"}
_YC=None
FALLBACK="AAPL MSFT NVDA AMZN GOOGL META AVGO TSLA JPM V UNH XOM LLY MA COST HD PG JNJ ABBV NFLX BAC CRM ORCL AMD KO WMT CVX MRK PEP ADBE TMO CSCO ACN MCD LIN ABT DIS QCOM INTU TXN CAT GE IBM AMGN GS PFE VZ NOW ISRG UBER PM SPGI AXP RTX HON BKNG LOW T NEE UNP BLK PGR ETN SYK LMT DE TJX VRTX ADP MU COP PANW ADI MDT BSX REGN MMC CB SCHW AMAT KLAC LRCX BA ANET PLD FI GILD SBUX MDLZ CI SO MO DUK ICE TMUS BMY".split()

def _get(url,retries=3,timeout=25):
    for i in range(retries):
        try: return urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=timeout).read()
        except Exception: time.sleep(1.5*(i+1))
    return None

def universe():
    raw=_get("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies")
    if raw:
        t=raw.decode("utf-8","ignore")
        out=re.findall(r'<a[^>]*href="https://www\.(?:nyse|nasdaq)\.com/[^"]*"[^>]*>([A-Z\.\-]{1,6})</a>',t)
        out=[s.replace(".","-") for s in dict.fromkeys(out)]
        if len(out)>=400: return out
    return FALLBACK

def bars(sym,rng="1y"):
    """Daily bars oldest to newest: list of dict(d,o,h,l,c,v). None on failure."""
    raw=_get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range={rng}&interval=1d")
    if not raw: return None
    try:
        r=json.loads(raw)["chart"]["result"][0]; q=r["indicators"]["quote"][0]; ts=r["timestamp"]
        out=[]
        for i,t in enumerate(ts):
            if None in (q["open"][i],q["high"][i],q["low"][i],q["close"][i]): continue
            out.append(dict(d=time.strftime("%Y-%m-%d",time.gmtime(t)),o=q["open"][i],h=q["high"][i],l=q["low"][i],c=q["close"][i],v=q["volume"][i] or 0))
        ny=datetime.datetime.now(ZoneInfo('America/New_York'))
        if out and out[-1]['d']==ny.strftime('%Y-%m-%d') and (ny.hour,ny.minute)<(16,10): out=out[:-1]   # today's bar is still forming
        return out
    except Exception: return None

def fetch_all(syms,workers=8,rng="2y"):
    res={}
    with cf.ThreadPoolExecutor(workers) as ex:
        for s,b in zip(syms,ex.map(lambda x:bars(x,rng),syms)):
            if b and len(b)>60: res[s]=b
    return res

def _yahoo_session():
    """Shared opener + crumb for Yahoo quoteSummary (the chart API needs neither)."""
    global _YC
    if _YC is None:
        cj=http.cookiejar.CookieJar()
        op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
        crumb=""
        try:
            try: op.open(urllib.request.Request("https://fc.yahoo.com/",headers=UA),timeout=20).read()
            except Exception: pass                      # sets the A3 cookie, then 404s
            crumb=op.open(urllib.request.Request("https://query1.finance.yahoo.com/v1/test/getcrumb",headers=UA),timeout=20).read().decode()
        except Exception: crumb=""
        _YC=(op,crumb)
    return _YC

def earnings_date(sym):
    """Next scheduled earnings date as 'YYYY-MM-DD' (Yahoo calendar; often an estimate). None if unknown."""
    try:
        op,crumb=_yahoo_session()
        if not crumb: return None
        u=("https://query1.finance.yahoo.com/v10/finance/quoteSummary/"+urllib.parse.quote(sym)
           +"?modules=calendarEvents&crumb="+urllib.parse.quote(crumb))
        raw=op.open(urllib.request.Request(u,headers=UA),timeout=20).read()
        ev=json.loads(raw)["quoteSummary"]["result"][0]["calendarEvents"]["earnings"]
        today=time.strftime("%Y-%m-%d",time.gmtime())
        fut=[x["fmt"] for x in ev.get("earningsDate",[]) if x.get("fmt") and x["fmt"]>=today]
        return min(fut) if fut else None
    except Exception: return None

def earnings_dates(syms,workers=6):
    """{SYMBOL: 'YYYY-MM-DD'} for the symbols given. Missing entries mean 'no known report'."""
    out={}
    syms=[s for s in dict.fromkeys(syms) if s]
    if not syms: return out
    with cf.ThreadPoolExecutor(workers) as ex:
        for s,d in zip(syms,ex.map(earnings_date,syms)):
            if d: out[s]=d
    return out
