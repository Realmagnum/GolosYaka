import json, subprocess, tempfile, re, statistics as st
from pathlib import Path
import torch
from transformers import AutoModel
APP=Path.home()/"Library/Application Support/GolosYaka"; AUDIO=APP/"Audio"
W=re.compile(r"[a-zA-Zа-яА-ЯёЁ0-9]+")
def toks(t): return W.findall((t or "").lower().replace("ё","е"))
def lev(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        cur=[i]
        for j,y in enumerate(b,1): cur.append(min(prev[j]+1,cur[j-1]+1,prev[j-1]+(x!=y)))
        prev=cur
    return prev[-1]
def dist(a,b):
    x,y=toks(a),toks(b); return lev(x,y)/max(len(x),len(y),1)
rows=[json.loads(l) for l in open("bench/v4_results.jsonl") if l.strip()]
rows=[r for r in rows if r.get("ok") and r["v4"]["e2e"].get("words") and r["v4"]["e2e"]["words"][-1]["end"]<=26][:40]
print("items",len(rows))
m=AutoModel.from_pretrained("models/gigaam-multilingual-v2", revision="rnnt", trust_remote_code=True, device="mps").eval()
d_v4_ml=[]; d_v3_ml=[]; d_v4_v3=[]; out=[]
try:
    terms=json.load(open(APP/"terms_dictionary.json"))
except Exception: terms=[]
canon=[t["canonical"] for t in terms if t.get("canonical")]
hits_v4=hits_ml=0
with tempfile.TemporaryDirectory() as tmp:
    for i,r in enumerate(rows,1):
        nid=r["id"]; src=AUDIO/f"{nid}.m4a"
        if not src.exists(): src=AUDIO/f"{nid}.wav"
        wav=Path(tmp)/f"{nid}.wav"
        subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-y","-i",str(src),"-ar","16000","-ac","1","-c:a","pcm_s16le",str(wav)],check=True)
        with torch.inference_mode():
            try:
                res=m.transcribe(str(wav), language=None)
                ml=res["e2e"].text
            except ValueError:
                res=m.transcribe_longform(str(wav), language=None)
                ml=res["e2e"].text
        v4=r["v4"]["e2e"]["text"]; v3=r.get("v3_raw") or ""
        d_v4_ml.append(dist(v4,ml)); d_v3_ml.append(dist(v3,ml)); d_v4_v3.append(dist(v4,v3))
        for c in canon:
            hits_v4+=c.lower() in v4.lower(); hits_ml+=c.lower() in ml.lower()
        out.append({"id":nid,"v3":v3,"v4":v4,"ml":ml,"d_v4_ml":dist(v4,ml)})
        if i%10==0: print(i,flush=True)
print(json.dumps({
 "items":len(out),
 "mean_word_dist_v4_vs_ml":round(st.mean(d_v4_ml),4),
 "mean_word_dist_v3_vs_ml":round(st.mean(d_v3_ml),4),
 "mean_word_dist_v4_vs_v3":round(st.mean(d_v4_v3),4),
 "identical_v4_ml":sum(1 for x in d_v4_ml if x==0),
 "canonical_hits_v4":hits_v4,"canonical_hits_ml":hits_ml,
},indent=2))
json.dump(out,open("bench/models_compare.json","w"),ensure_ascii=False,indent=1)
