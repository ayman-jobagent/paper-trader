"""Free fundamentals (SEC EDGAR), news headlines (Google News RSS) and the LLM call (Groq)."""
import json, os, re, time, urllib.request, urllib.parse, xml.etree.ElementTree as ET
UA={"User-Agent":"Mozilla/5.0 paper-trader research bot-admin@example.org"}
def _get(url,timeout=25,headers=None,tries=2):
    for i in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(url,headers=headers or UA),timeout=timeout).read()
        except Exception: time.sleep(1+i)
    return None

_CIK=None
def cik(sym):
    global _CIK
    if _CIK is None:
        raw=_get("https://www.sec.gov/files/company_tickers.json")
        _CIK={v["ticker"].upper():int(v["cik_str"]) for v in json.loads(raw).values()} if raw else {}
    return _CIK.get(sym.upper().replace("-","."), _CIK.get(sym.upper()))

def _annual(facts,names,unit="USD"):
    for n in names:
        f=facts.get("us-gaap",{}).get(n)
        if not f or unit not in f["units"]: continue
        rows=[r for r in f["units"][unit] if r.get("form") in ("10-K","10-K/A") and r.get("fp")=="FY" and r.get("start") and r.get("end")]
        by={}
        for r in rows:
            d=(r["end"]); days=(time.mktime(time.strptime(r["end"],"%Y-%m-%d"))-time.mktime(time.strptime(r["start"],"%Y-%m-%d")))/86400
            if 300<days<400: by[d]=r["val"]
        if len(by)>=2: return [by[k] for k in sorted(by)][-3:]
    return None

def _latest(facts,names,unit="USD"):
    for n in names:
        f=facts.get("us-gaap",{}).get(n)
        if not f or unit not in f["units"]: continue
        rows=sorted(f["units"][unit],key=lambda r:r["end"])
        if rows: return rows[-1]["val"]
    return None

def fundamentals(sym,price):
    c=cik(sym)
    if not c: return None
    raw=_get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c:010d}.json",timeout=40)
    if not raw: return None
    try:
        facts=json.loads(raw)["facts"]
        rev=_annual(facts,["Revenues","RevenueFromContractWithCustomerExcludingAssessedTax","SalesRevenueNet"])
        ni=_annual(facts,["NetIncomeLoss"])
        out={}
        if rev and rev[-2]>0: out["rev_growth"]=rev[-1]/rev[-2]-1
        if rev and ni and rev[-1]>0: out["net_margin"]=ni[-1]/rev[-1]
        sh=None
        dei=facts.get("dei",{}).get("EntityCommonStockSharesOutstanding")
        if dei:
            rows=sorted(dei["units"]["shares"],key=lambda r:r["end"]); sh=rows[-1]["val"]
        if sh and rev and rev[-1]>0: out["ps"]=price*sh/rev[-1]
        if ni and sh and ni[-1]>0: out["pe"]=price*sh/ni[-1]
        debt=_latest(facts,["LongTermDebt","LongTermDebtNoncurrent"]); eq=_latest(facts,["StockholdersEquity"])
        if debt is not None and eq and eq>0: out["debt_eq"]=debt/eq
        return out or None
    except Exception: return None

def news(sym,n=5):
    raw=_get("https://news.google.com/rss/search?q="+urllib.parse.quote(f"{sym} stock when:3d")+"&hl=en-US&gl=US&ceid=US:en",headers={"User-Agent":"Mozilla/5.0"})
    if not raw: return []
    try:
        items=ET.fromstring(raw).findall(".//item")[:n]
        return [i.findtext("title","").strip() for i in items]
    except Exception: return []

def llm(prompt,system="",max_tokens=900):
    key=os.environ.get("LLM_API_KEY")
    if not key: return None
    body=json.dumps({"model":os.environ.get("LLM_MODEL","openai/gpt-oss-120b"),"reasoning_effort":"low","temperature":0.2,"max_tokens":max_tokens,
        "response_format":{"type":"json_object"},"messages":[{"role":"system","content":system},{"role":"user","content":prompt}]}).encode()
    try:
        r=urllib.request.urlopen(urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",data=body,
            headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","User-Agent":"Mozilla/5.0"}),timeout=60).read()
        return json.loads(json.loads(r)["choices"][0]["message"]["content"])
    except Exception as e:
        print("llm error",type(e).__name__); return None
