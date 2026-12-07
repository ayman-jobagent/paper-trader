"""Free market data: S&P 500 list (Wikipedia) and daily bars (Yahoo Finance chart API). Stdlib only."""
import json, re, time, datetime, urllib.request, urllib.parse, concurrent.futures as cf
from zoneinfo import ZoneInfo
UA={"User-Agent":"Mozilla/5.0"}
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
