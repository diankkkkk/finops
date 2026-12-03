# Standalone mock server: serves the built dist/ + canned /data responses so the
# DATA-RENDERING code paths can be visually verified without a warehouse.
import json, random
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
import uvicorn

DIST = Path(__file__).resolve().parent.parent / 'dist'
app = FastAPI()

@app.get('/data/kpis')
def kpis(): return {"total_trades":30000,"reconciled":28789,"breaks":1211,"high_sev":101,"pending":0,"total_notional":20.1e9,"breaking_notional":4.9e9,"stp_pct":97.76}

@app.get('/data/blotter')
def blotter(status=None, asset_class=None, search=None, pod=None, currency=None, slow=None):
    if slow:  # simulate a slow warehouse query to eyeball the loading skeleton
        import time; time.sleep(float(slow))
    # 1,000 rows — matches the prod LIMIT 1000 so virtualization is exercised.
    rows=[]
    pods=["Meridian-RVF","Aegis-EMEA","Halden-MSM","Sable-EMF"]
    tks=["AAPL","USDJPY","CDS-ITRX-5Y","MSFT","EURUSD","NIKKEI225"]
    for i in range(1000):
        b=random.choice([0,0,0,0,0,1,2,3,5])
        rows.append({"trade_id":f"TRD-20260911-{i:05d}","source_pod":random.choice(pods)+f"-0{random.randint(1,7)}","pod_code":random.choice(pods),"side":random.choice(["BUY","SELL"]),"ticker":random.choice(tks),"notional":random.randint(20,160)*1e6,"currency":random.choice(["USD","JPY","EUR","GBP"]),"counterparty_id":f"CP0{random.randint(1,9)}","break_count":b,"overall_status":"BREAK" if b else random.choice(["RECONCILED","RECONCILED","PENDING"]),"trade_date":"2026-09-11","trade_ts":f"2026-09-11T{9+i%8:02d}:{i%60:02d}:00"})
    return rows

@app.get('/data/anomaly-history')
def anomaly():
    # Match REAL vw_failure_anomaly units: values are PERCENTAGES, not fractions
    # (obs_rate ~25%, 3σ threshold ~38%). Keeps the mock honest to prod scale.
    out=[]
    for i in range(30):
        r=random.uniform(20.0,32.0); spike=i in (12,18)
        out.append({"trade_date":f"2026-08-{i+1:02d}","observed_failure_rate":45.0 if spike else r,"three_sigma_threshold":38.0,"detected_spike_flag":spike})
    return out

@app.get('/data/readiness-rail')
def readiness(pod=None):
    # whole-book default; ?pod= returns a scaled-down, differently-funded set so
    # the pod-reactive rescope is visible locally.
    f = 0.04 if pod else 1.0   # a single pod is ~4% of the book
    base = [
        ("SECURITIES","EUR",6473e6, 6159e6),
        ("CASH","USD",     38829e6,41730e6),
        ("SECURITIES","USD",38829e6,46658e6),
        ("CASH","EUR",     6473e6, 8226e6),
    ]
    if pod:  # perturb per pod so different pods look different
        import hashlib
        h=int(hashlib.md5(pod.encode()).hexdigest(),16)
        base=[(rt,cc,req*f,av*f*(0.85+((h>>i)%30)/100.0)) for i,(rt,cc,req,av) in enumerate(base)]
    else:
        base=[(rt,cc,req*f,av*f) for rt,cc,req,av in base]
    return [{"resource_type":rt,"currency":cc,"total_required_amount":req,
             "total_available_amount":av,"total_shortfall_amount":max(0,req-av)} for rt,cc,req,av in base]

@app.get('/data/trade/{trade_id}')
def trade_detail(trade_id: str):
    doms=[("internal_frontback","Internal Front-to-Back"),("nyfix_confirmation","NYFIX Matching / Confirmation"),
          ("settlement","Settlement & Clearing"),("position","Position vs Custodian"),("cash_nostro","Cash / Nostro"),
          ("margin_collateral","Margin & Collateral"),("valuation_pnl","Valuation / P&L"),("reg_reporting","Regulatory Reporting")]
    checks=[]
    for i,(d,lbl) in enumerate(doms):
        st="BREAK" if i==3 else ("NA" if i in (1,4) else "PASS")
        checks.append({"domain":d,"domain_seq":i+1,"domain_label":lbl,"status":st,"severity":"HIGH" if st=="BREAK" else "",
                       "root_cause":"","reason_code":"QTY_MISMATCH","break_description":("Mismatch on quantity: our booking vs custodian differ beyond tolerance." if st=="BREAK" else ""),
                       "our_value":("" if st=="NA" else f"quantity = {5094 if st=='BREAK' else 101}"),
                       "their_value":("" if st=="NA" else f"quantity = {5348 if st=='BREAK' else 101}"),"suggested_action":""})
    return {"trade":{"trade_id":trade_id,"ticker":"AAPL","asset_class":"EQUITY","side":"SELL","quantity":5094,"notional":84e6,
                     "currency":"USD","counterparty_id":"CP03","book":"MSM","custodian_id":"CU08","venue":"TSE",
                     "trade_date":"2026-09-11","settle_date":"2026-09-12","order_id":"NYF20260911-1024000","trader":"TRADER-050",
                     "account_id":"AC08","overall_status":"BREAK"},
            "checks":checks,"break_detail":[],"fix_messages":[],"readiness":None,"playbook":{}}

@app.get('/data/pod-stats')
def podstats():
    pods=[]; random.seed(7)
    for i in range(56):
        rate=random.gauss(0.27,0.10); rate=max(0.02,rate)
        out=rate>0.44
        pods.append({"pod":f"Pod-{i}","pod_code":random.choice(['RVF','EMF','MSM','SFF','GMF'])+f"-0{random.randint(1,7)}","pod_strategy":"x","trades":random.randint(6,14),"breaks":int(rate*10),"break_rate":min(rate,0.62),"breaking_notional":1e6,"high_sev":1,"is_outlier":out,"low_volume":random.random()<0.15})
    return {"pods":pods,"mean":0.27,"stddev":0.10,"threshold":0.44,"min_trades":6,"total_pods":56,"total_breaks":140}

@app.get('/data/trade-map')
def trademap():
    # ~4000 mock trades for the Trade Map viz (id + status + group-by dims)
    pods=['RVF-01','RVF-03','EMF-02','MSM-05','GMF-04','SFF-07','COF-02','LSE-06','FIA-03','MSM-01']
    cps=[f'CP{n:02d}' for n in range(1,17)]
    ccys=['USD','USD','USD','EUR','GBP','JPY','CHF','CAD']
    acs=['EQUITY','EQUITY','BOND','SWAP','FX']
    tks=['AAPL','MSFT','JPM','USDJPY','CDS-ITRX-5Y','SHEL','NIKKEI225','EURUSD']
    out=[]
    for i in range(4000):
        r=random.random()
        st='BREAK' if r<0.04 else ('PENDING' if r<0.30 else 'RECONCILED')
        out.append({"id":f"TRD-20260911-{i:05d}","st":st,"pod":random.choice(pods),
                    "cp":random.choice(cps),"ccy":random.choice(ccys),"ac":random.choice(acs),
                    "tk":random.choice(tks),"sd":random.choice(['BUY','SELL']),"nt":random.randint(20,160)*1e6})
    return out

@app.get('/data/sim-clock')
def clock():
    # PLAYING: anchor sim=08:00 at "now", accel 120 → the client interpolates the
    # day forward from 8am (so local dev shows the live trickle). Set MOCK_PARKED=1
    # to park at close instead.
    import os, datetime
    now = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")
    if os.getenv("MOCK_PARKED"):
        return {"sim_now_ts":"2026-09-11T20:00:00","sim_end_ts":"2026-09-11T20:00:00",
                "sim_start_ts":"2026-09-11T08:00:00","trading_day_date":"2026-09-11","paused":False,
                "acceleration_factor":120.0,"anchor_real_ts":now,"anchor_sim_ts":"2026-09-11T20:00:00","server_now_ts":now}
    return {"sim_now_ts":"2026-09-11T08:00:00","sim_end_ts":"2026-09-11T20:00:00",
            "sim_start_ts":"2026-09-11T08:00:00","trading_day_date":"2026-09-11","paused":False,
            "acceleration_factor":120.0,"anchor_real_ts":now,"anchor_sim_ts":"2026-09-11T08:00:00","server_now_ts":now}
# static
@app.get('/')
def idx(): return FileResponse(DIST/'index.html', media_type='text/html')
@app.get('/{fp:path}')
def static(fp):
    for c in [DIST/fp, DIST/'assets'/fp]:
        if c.exists() and c.is_file():
            sfx=c.suffix.lower(); ct={'js':'application/javascript','css':'text/css','html':'text/html'}.get(sfx[1:],'application/octet-stream')
            return FileResponse(c, media_type=ct)
    return FileResponse(DIST/'index.html', media_type='text/html')

if __name__=='__main__':
    uvicorn.run(app, host='127.0.0.1', port=8096, log_level='warning')
