"""Tiny static+stub server for LOCAL theme screenshots only. Serves the built
dist/ and returns canned /data JSON so Playwright can render every panel in both
themes without the warehouse. Neutral filename (not mock_server.py)."""
import json, http.server, socketserver, os
from pathlib import Path

DIST = Path(__file__).resolve().parent.parent / "dist"
PORT = 8097

DATA = {
    "/data/kpis": {"total_trades":30000,"reconciled":28781,"breaks":1219,"high_sev":101,
                   "pending":0,"total_notional":20.1e9,"breaking_notional":4.9e9,"stp_pct":97.76},
    "/data/sim-clock": {"sim_now_ts":"2026-09-11T20:00:00","acceleration_factor":10,
                        "paused":True,"trading_day_date":"2026-09-11",
                        "sim_start_ts":"2026-09-11T09:00:00","sim_end_ts":"2026-09-11T20:00:00",
                        "streaming_clock":False},
    "/data/ai-model": {"active":"claude-opus-4-8","models":[
        {"id":"claude-opus-4-8","label":"Claude Opus 4.8","category":"proprietary"},
        {"id":"gpt-5","label":"GPT-5","category":"proprietary"},
        {"id":"llama-4-maverick","label":"Llama 4 Maverick","category":"open-source"}]},
}

def blotter(n=60):
    import random; random.seed(7)
    ac=["EQ","FX","IRS","CDS","GOVT"]; ccy=["USD","EUR","GBP","JPY"]; st=["RECONCILED","PENDING","BREAK"]
    out=[]
    for i in range(n):
        s=random.choices(st,weights=[80,12,8])[0]
        out.append({"trade_id":f"TRD-2026091{i%3}-{10000+i}","order_id":f"ORD-{5000+i}",
            "asset_class":random.choice(ac),"ticker":random.choice(["AAPL","MSFT","BUND","UST10Y","EURUSD"]),
            "side":random.choice(["BUY","SELL"]),"quantity":random.randint(1,9000)*100,
            "price":round(random.uniform(50,500),2),"notional":random.randint(1,90)*1e6,
            "currency":random.choice(ccy),"trade_date":"2026-09-11","settle_date":"2026-09-13",
            "counterparty_id":random.choice(["GS","JPM","MS","BofA","Citi"]),"overall_status":s,
            "priority":random.choice(["HIGH","MEDIUM","LOW"]),"break_count":1 if s=="BREAK" else 0,
            "high_sev_count":1 if s=="BREAK" and random.random()<.4 else 0,"pending_count":1 if s=="PENDING" else 0,
            "pass_count":8 if s=="RECONCILED" else random.randint(3,7),"na_count":0,
            "breaking_domains":"settlement" if s=="BREAK" else "","age_days":0,
            "source_pod":f"Aster GMF-0{i%7+1}","pod_code":f"GMF-0{i%7+1}","pod_strategy":"Aster",
            "clearing_broker_id":"CLR1","clearing_broker_name":random.choice(["Goldman Sachs & Co","J.P. Morgan Securities","Citigroup Global Markets"]),
            "trader":"J. Doe","venue":"XNYS","custodian_id":"CUST1","account_id":"ACC1","book":"MACRO"})
    return out

def trade_map(n=1200):
    import random; random.seed(3); st=["RECONCILED","PENDING","BREAK"]
    return [{"id":f"T{i}","st":random.choices(st,weights=[80,12,8])[0],"pod":f"GMF-0{i%7+1}",
             "cp":random.choice(["GS","JPM","MS"]),"ccy":random.choice(["USD","EUR"]),
             "ac":random.choice(["EQ","FX","IRS"]),"tk":"AAPL","sd":"BUY","nt":random.randint(1,90)*1e6,
             "clr":random.choice(["Goldman Sachs & Co","J.P. Morgan Securities"])} for i in range(n)]

def readiness():
    base=[("CASH","USD",9.2e9,8.9e9),("CASH","EUR",3.1e9,3.0e9),("SEC","USD",5.4e9,5.4e9),
          ("SEC","EUR",2.2e9,2.0e9),("MARGIN","USD",1.1e9,1.05e9)]
    return [{"resource_type":rt,"currency":cc,"total_required_amount":req,"total_available_amount":av,
             "total_shortfall_amount":max(0,req-av),"total_committed_support":0,
             "count_shortfall_trades":0 if av>=req else 3,"count_covered_by_support":0,
             "primary_owner_queue":"Treasury"} for rt,cc,req,av in base]

def anomaly():
    import random; random.seed(5); out=[]
    for d in range(30):
        r=round(random.uniform(2.5,4.5),2)
        out.append({"trade_date":f"2026-08-{d+1:02d}","observed_failure_rate":r,
            "prior_mean":3.4,"prior_stddev":.5,"three_sigma_threshold":4.9,
            "detected_spike_flag":r>4.9,"z_score":None,"detection_status_label":None})
    return out

def pod_stats():
    import random; random.seed(9); pods=[]
    for i in range(56):
        t=random.randint(60,95); b=random.randint(0,7)
        pods.append({"pod":f"Aster GMF-0{i%7+1}","pod_code":f"GMF-0{i%7+1}","pod_strategy":"Aster",
            "trades":t,"breaks":b,"break_rate":b/t,"breaking_notional":b*1e7,"high_sev":min(b,3),
            "low_volume":False,"is_outlier":b>=6})
    return {"pods":pods,"mean":.04,"stddev":.02,"threshold":.06,"total_pods":56,
            "total_breaks":sum(p["breaks"] for p in pods)}

class H(http.server.SimpleHTTPRequestHandler):
    def _send(self, obj, ct="application/json"):
        body=json.dumps(obj).encode() if ct=="application/json" else obj
        self.send_response(200); self.send_header("Content-Type",ct)
        self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        p=self.path.split("?")[0]
        if p in DATA: return self._send(DATA[p])
        if p=="/data/blotter": return self._send(blotter())
        if p=="/data/trade-map": return self._send(trade_map())
        if p=="/data/readiness-rail": return self._send(readiness())
        if p=="/data/anomaly-history": return self._send(anomaly())
        if p=="/data/pod-stats": return self._send(pod_stats())
        if p.startswith("/data/"): return self._send({})
        # static
        f = DIST/"index.html" if p=="/" else DIST/p.lstrip("/")
        if not f.exists(): f=DIST/"index.html"
        ct = ("text/html" if f.suffix==".html" else "application/javascript" if f.suffix==".js"
              else "text/css" if f.suffix==".css" else "application/octet-stream")
        return self._send(f.read_bytes(), ct)
    def log_message(self,*a): pass

if __name__=="__main__":
    os.chdir(DIST)
    with socketserver.TCPServer(("127.0.0.1",PORT),H) as s:
        print(f"serving on {PORT}"); s.serve_forever()
