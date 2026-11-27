import json, subprocess, tempfile, re, statistics as st
from pathlib import Path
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
rows=[json.loads(l) for l in open("bench/v4_results.jsonl") if l.strip()]
rows=[r for r in rows if r.get("ok") and r["v4"]["e2e"].get("words") and r["v4"]["e2e"]["words"][-1]["end"]<=26][:20]
res={"24":[],"64":[]}
with tempfile.TemporaryDirectory() as tmp:
    for r in rows:
        nid=r["id"]; src=AUDIO/f"{nid}.m4a"
        if not src.exists(): src=AUDIO/f"{nid}.wav"
        base=Path(tmp)/f"{nid}.wav"
        subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-y","-i",str(src),"-ar","16000","-ac","1","-c:a","pcm_s16le",str(base)],check=True)
        base_txt=json.loads(subprocess.run(["/tmp/gigaam4-cli","-m","runtime_assets","--json",str(base)],capture_output=True,text=True,check=True).stdout)["text"]
        for br in ("24","64"):
            enc=Path(tmp)/f"{nid}_{br}.m4a"; back=Path(tmp)/f"{nid}_{br}.wav"
            subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-y","-i",str(base),"-c:a","aac","-b:a",f"{br}k",str(enc)],check=True)
            subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-y","-i",str(enc),"-ar","16000","-ac","1","-c:a","pcm_s16le",str(back)],check=True)
            txt=json.loads(subprocess.run(["/tmp/gigaam4-cli","-m","runtime_assets","--json",str(back)],capture_output=True,text=True,check=True).stdout)["text"]
            a,b=toks(txt),toks(base_txt); res[br].append(lev(a,b)/max(len(a),len(b),1))
for br in res:
    print(br,"kbps: mean word diff",round(st.mean(res[br]),4),"identical",sum(1 for x in res[br] if x==0),"/",len(res[br]),"max",round(max(res[br]),3))
