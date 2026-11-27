import argparse, json, subprocess, tempfile, re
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
ap=argparse.ArgumentParser(); ap.add_argument("--limit",type=int,default=25); ap.add_argument("--max-seconds",type=float,default=26)
a=ap.parse_args()
rows=[json.loads(l) for l in open("bench/v4_results.jsonl") if l.strip()]
rows=[r for r in rows if r.get("ok") and r["v4"].get("e2e",{}).get("text") and (r["v4"]["e2e"].get("words") or [{"end":999}])[-1]["end"]<=a.max_seconds][:a.limit]
dists=[]; same=0
with tempfile.TemporaryDirectory() as tmp:
    for r in rows:
        nid=r["id"]; src=AUDIO/f"{nid}.m4a"
        if not src.exists(): src=AUDIO/f"{nid}.wav"
        wav=Path(tmp)/f"{nid}.wav"
        subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-y","-i",str(src),"-ar","16000","-ac","1","-c:a","pcm_s16le",str(wav)],check=True)
        outs=[]
        for d in ["runtime_assets","assets_fp32"]:
            o=subprocess.run(["/tmp/gigaam4-cli","-m",d,"--head","e2e","--json",str(wav)],capture_output=True,text=True,check=True)
            outs.append(json.loads(o.stdout)["text"])
        x,y=toks(outs[0]),toks(outs[1]); d=lev(x,y)/max(len(x),len(y),1)
        dists.append(d); same+= d==0
        print(nid, f"{d:.3f}", "| int8:",outs[0][:55],"| fp32:",outs[1][:55])
print(json.dumps({"items":len(dists),"identical":same,"identical_share":round(same/max(len(dists),1),3),"mean":round(sum(dists)/max(len(dists),1),4),"max":round(max(dists),4) if dists else 0},indent=2))
