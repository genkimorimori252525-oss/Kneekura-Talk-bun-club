"""Live, selected-line visual/audio preview. Uses the same timing and motion as export."""
import tempfile
import time
import threading
import queue
from pathlib import Path
from copy import deepcopy

def open_preview(parent, config, get_line, directory, engine):
    import tkinter as tk
    from tkinter import ttk
    from PIL import Image, ImageTk, ImageDraw, ImageFont
    from common.expressions import expression_assets
    win=tk.Toplevel(parent); win.title("リアルタイムプレビュー（選択セリフ）")
    win.geometry("700x520")
    canvas=tk.Canvas(win,width=640,height=360,background="#20242b",highlightthickness=0)
    canvas.pack(fill="both",expand=True)
    bar=ttk.Frame(win); bar.pack(fill="x")
    pos=tk.DoubleVar(value=0); status=tk.StringVar(value="音声準備中")
    slider=ttk.Scale(bar,from_=0,to=3,variable=pos); slider.pack(side="left",fill="x",expand=True)
    ttk.Label(win,textvariable=status).pack()
    tmp=tempfile.TemporaryDirectory(prefix="talkbun_preview_")
    results=queue.Queue()
    audio=None; duration=3_000_000; runs=[]; anchor=None; token=0; closed=False
    images={}; active_signature=None; last_render=None; photo=None
    pending_signature=None; changed_at=0
    if parent.grab_current()==parent: parent.grab_release()
    def sound(stop=False):
        try:
            import winsound
            winsound.PlaySound(None if stop else str(audio), 0 if stop else winsound.SND_FILENAME|winsound.SND_ASYNC)
        except (ImportError,RuntimeError): pass
    def request(line):
        nonlocal token, active_signature, anchor, audio, duration, runs, pending_signature, changed_at
        ch=deepcopy(config["characters"][line["character"]])
        signature=(line["character"],line["text"],line.get("audio",""),ch.get("speaker"),config.get("fps"),config.get("threshold"),config.get("mouth_interval"))
        if signature==active_signature: return
        if signature!=pending_signature:
            pending_signature=signature; changed_at=time.monotonic(); return
        if time.monotonic()-changed_at<0.4: return
        active_signature=signature; token+=1; current=token
        anchor=None; sound(True); audio=None; duration=3_000_000; runs=[]
        slider.configure(to=3); pos.set(0); status.set("音声生成中（映像設定は即時反映）")
        def worker():
            try:
                out=Path(tmp.name)/f"{current}.wav"
                if line.get("audio"):
                    import shutil
                    p=engine.to_wav((directory/line["audio"]).resolve(),out)
                    if p!=out: shutil.copyfile(p,out)
                else: engine.voicevox(line["text"],ch.get("speaker",3),out)
                d,r=engine.mouth_runs(out,int(config.get("fps",30)),float(config.get("mouth_interval",.08)),float(config.get("threshold",.12)),True)
                results.put((current,out,d,r,None))
            except Exception as e: results.put((current,None,3_000_000,[],str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def play():
        nonlocal anchor
        if not audio:
            status.set("音声準備完了後に再生してください"); return
        pos.set(0); anchor=time.monotonic(); sound()
    def stop():
        nonlocal anchor
        anchor=None; sound(True)
    ttk.Button(bar,text="先頭から再生",command=play).pack(side="left")
    ttk.Button(bar,text="停止",command=stop).pack(side="left")
    slider.bind("<ButtonPress-1>",lambda e:stop())
    def draw(line,t):
        nonlocal photo
        w=max(320,canvas.winfo_width()); h=max(180,canvas.winfo_height())
        ch=config["characters"][line["character"]]
        assets=expression_assets(ch,line.get("expression","通常"))
        state=next((s for a,b,s in runs if a<=t<b),"closed")
        path=assets.get(state) or assets["open" if state=="half" else "closed"]
        fi=min(duration,engine.seconds(line.get("in_seconds",0))) if line.get("in","none")!="none" else 0
        fo=min(duration-fi,engine.seconds(line.get("out_seconds",0))) if line.get("out","none")!="none" else 0
        m=engine.motion(ch,line.get("in","none"),line.get("out","none"),fi,fo,t,duration)
        ratio=float(config.get("width",1920))/float(config.get("height",1080))
        vw=min(w,int(h*ratio)); vh=min(h,int(w/ratio))
        im=Image.new("RGBA",(vw,vh),(42,46,54,255))
        if path:
            full=(directory/path).resolve()
            if full not in images: images[full]=Image.open(full).convert("RGBA")
            sprite=images[full]
            factor=min(vw/sprite.width,vh/sprite.height)*max(.001,m["scale_x"])
            sprite=sprite.resize((max(1,round(sprite.width*factor)),max(1,round(sprite.height*factor))),Image.Resampling.BILINEAR)
            if m["alpha"]<1: sprite.putalpha(sprite.getchannel("A").point(lambda x:round(x*m["alpha"])))
            x=round(vw*(1+m["position_x"])/2-sprite.width/2)
            y=round(vh*(1-m["position_y"])/2-sprite.height/2)
            im.alpha_composite(sprite,(x,y))
        draw=ImageDraw.Draw(im)
        size=max(12,round(vh*float(config.get("subtitle_size",8))/130))
        try: font=ImageFont.truetype("meiryo.ttc",size)
        except OSError: font=ImageFont.load_default()
        lines=[]; buf=""
        for char in line["text"]:
            if char=="\n" or draw.textlength(buf+char,font=font)>vw*.9:
                lines.append(buf); buf="" if char=="\n" else char
            else: buf+=char
        lines.append(buf)
        draw.multiline_text((vw/2,vh*(1-float(config.get("subtitle_y",-.78)))/2),"\n".join(lines),font=font,
                            fill=ch.get("color","#FFFFFF"),anchor="mm",align="center",stroke_width=2,stroke_fill="black")
        photo=ImageTk.PhotoImage(im); canvas.delete("all"); canvas.create_image(w//2,h//2,image=photo)
    def tick():
        nonlocal audio,duration,runs,anchor,last_render
        if closed: return
        try:
            line=deepcopy(get_line())
            request(line)
            while not results.empty():
                k,p,d,r,err=results.get_nowait()
                if k!=token: continue
                audio,duration,runs=p,d,r
                slider.configure(to=duration/1e6)
                status.set("音声準備完了" if not err else "音声未生成: "+err)
            if anchor is not None:
                p=time.monotonic()-anchor
                if p>=duration/1e6: stop(); p=duration/1e6
                pos.set(p)
            t=min(duration,max(0,round(pos.get()*1e6)))
            signature=(str(line),t,canvas.winfo_width(),canvas.winfo_height(),token,len(runs))
            if signature!=last_render:
                draw(line,t); last_render=signature
        except Exception as e: status.set(str(e))
        win.after(33,tick)
    def close():
        nonlocal closed
        closed=True; sound(True); win.destroy()
        if parent.winfo_exists(): parent.grab_set()
        # Workers may still be generating; keep the temp directory until their
        # closures are released rather than deleting an in-use audio file.
    def destroyed(event):
        nonlocal closed
        if event.widget==win:
            closed=True; sound(True)
    win.bind("<Destroy>",destroyed)
    win.protocol("WM_DELETE_WINDOW",close)
    tick()
