import os, re, uuid, zipfile, shutil, subprocess
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from faster_whisper import WhisperModel

BASE=Path(__file__).parent
WORK=BASE/"work"; WORK.mkdir(exist_ok=True)
STATIC=BASE/"static"
app=FastAPI(title="Clip Mobile")
app.mount("/static",StaticFiles(directory=STATIC),name="static")
_model=None

def whisper_model():
    global _model
    if _model is None:
        _model=WhisperModel(os.getenv("WHISPER_MODEL","tiny"),device=os.getenv("WHISPER_DEVICE","cpu"),compute_type=os.getenv("WHISPER_COMPUTE_TYPE","int8"))
    return _model

def run(cmd):
    p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    if p.returncode: raise RuntimeError(p.stderr[-1800:])
    return p.stdout

def srt_time(t):
    ms=max(0,int(t*1000)); h,ms=divmod(ms,3600000); m,ms=divmod(ms,60000); s,ms=divmod(ms,1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def choose_windows(segs,duration,length,count):
    words={"why","how","what","never","best","worst","amazing","crazy","impossible","secret","mistake","love","hate","actually","shocking","wait","wow","because","important","finally"}
    candidates=[]; step=max(5,length//3)
    for start in range(0,max(1,int(duration-length+1)),step):
        end=min(duration,start+length); chosen=[s for s in segs if s["end"]>start and s["start"]<end]
        txt=" ".join(s["text"] for s in chosen).lower(); n=len(re.findall(r"\w+",txt))
        if n<8: continue
        hits=sum(bool(re.search(r"\b"+re.escape(w)+r"\b",txt)) for w in words)
        score=min(n/max(1,length),3)*2+hits*1.7+txt.count("?")*1.2
        candidates.append((score,start,end))
    candidates.sort(reverse=True); picked=[]
    for score,start,end in candidates:
        if all(abs(start-p[1])>=length*.75 for p in picked): picked.append((score,start,end))
        if len(picked)>=count: break
    if not picked and segs:
        for s in segs[:count]:
            st=max(0,min(s["start"],max(0,duration-length))); picked.append((0,st,min(duration,st+length)))
    return sorted(picked,key=lambda x:x[1])

def make_clip(src,dest,start,end,segs,workdir,number):
    rows=[]; idx=1
    for s in segs:
        st=max(start,s["start"]); en=min(end,s["end"])
        if en<=st: continue
        txt=re.sub(r"[\r\n]+"," ",s["text"]).replace("-->","→").strip()
        rows += [str(idx),f"{srt_time(st-start)} --> {srt_time(en-start)}",txt,""]; idx+=1
    sub=workdir/f"sub_{number}.srt"; sub.write_text("\n".join(rows),encoding="utf-8")
    path=str(sub.resolve()).replace("\\","\\\\").replace(":","\\:").replace("'","\\'")
    vf=f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,subtitles='{path}':force_style='FontName=Arial,FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=3,Shadow=1,Alignment=2,MarginV=100'"
    run(["ffmpeg","-y","-ss",str(start),"-i",str(src),"-t",str(end-start),"-vf",vf,"-c:v","libx264","-preset","veryfast","-crf","25","-c:a","aac","-b:a","128k","-movflags","+faststart",str(dest)])

@app.get("/",response_class=HTMLResponse)
def home(): return (STATIC/"index.html").read_text(encoding="utf-8")

@app.post("/api/process")
async def process_video(video:UploadFile=File(...),clip_length:int=Form(45),clip_count:int=Form(5),language:str=Form("en")):
    if not video.filename: raise HTTPException(400,"Please choose a video.")
    job=WORK/uuid.uuid4().hex; job.mkdir(parents=True)
    source=job/("source"+(Path(video.filename).suffix or ".mp4"))
    try:
        with source.open("wb") as f: shutil.copyfileobj(video.file,f)
        duration=float(run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(source)]).strip())
        if duration<=0: raise RuntimeError("Could not read video duration.")
        model=whisper_model()
        iterator,_=model.transcribe(str(source),language=None if language=="auto" else language,vad_filter=True)
        segs=[{"start":float(s.start),"end":float(s.end),"text":s.text.strip()} for s in iterator if s.text.strip()]
        if not segs: raise RuntimeError("No speech detected. Try a video with clear spoken audio.")
        length=min(max(15,clip_length),90); count=min(max(1,clip_count),10)
        picks=choose_windows(segs,duration,length,count)
        if not picks: raise RuntimeError("Could not find suitable moments.")
        out=job/"clips"; out.mkdir()
        made=[]
        for i,(_,start,end) in enumerate(picks,1):
            dest=out/f"clip_{i:02}.mp4"; make_clip(source,dest,start,end,segs,job,i); made.append(dest)
        bundle=job/"Clip_Mobile_Exports.zip"
        with zipfile.ZipFile(bundle,"w",zipfile.ZIP_DEFLATED) as z:
            for p in made: z.write(p,p.name)
        return {"ok":True,"clips":len(made),"download":f"/api/download/{job.name}","message":f"Created {len(made)} clips."}
    except Exception as e:
        shutil.rmtree(job,ignore_errors=True)
        raise HTTPException(500,f"Clip processing failed: {e}")

@app.get("/api/download/{job_id}")
def download(job_id:str):
    if not re.fullmatch(r"[a-f0-9]{32}",job_id): raise HTTPException(404,"Not found")
    bundle=WORK/job_id/"Clip_Mobile_Exports.zip"
    if not bundle.exists(): raise HTTPException(404,"Export not found")
    return FileResponse(bundle,filename="Clip_Mobile_Exports.zip",media_type="application/zip")
