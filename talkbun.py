"""Kneekura Talk Bun Club — local dialogue editor and CapCut draft generator."""
import argparse
import json
import math
import re
import struct
import subprocess
import tempfile
import wave
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

US = 1_000_000
EFFECTS = ("none", "fade", "left", "right", "up", "down", "zoom", "pop")
DEFAULT = {
    "draft_name": "Talk Bun 001", "draft_folder": "", "width": 1920, "height": 1080,
    "fps": 30, "gap": 0.15, "threshold": 0.12, "mouth_interval": 0.08,
    "show_idle": True, "background": "", "characters": {
        "大阪": {"closed": "", "open": "", "half": "", "x": -0.55, "y": -0.12,
                "scale": 0.65, "color": "#FFFFFF", "speaker": 3},
        "まどか": {"closed": "", "open": "", "half": "", "x": 0.55, "y": -0.12,
                "scale": 0.65, "color": "#FF9BCB", "speaker": 2}
    }, "subtitle_size": 8, "subtitle_y": -0.78,
    "lines": []
}


def seconds(n):
    return round(float(n) * US)


def voicevox(text, speaker, output):
    base = "http://127.0.0.1:50021"
    query = urlencode({"text": text, "speaker": int(speaker)})
    with urlopen(Request(base + "/audio_query?" + query, data=b"", method="POST"), timeout=60) as r:
        body = r.read()
    query = urlencode({"speaker": int(speaker)})
    with urlopen(Request(base + "/synthesis?" + query, data=body, headers={"Content-Type": "application/json"}, method="POST"), timeout=180) as r:
        output.write_bytes(r.read())


def to_wav(path, output):
    try:
        with wave.open(str(path), "rb") as w:
            if w.getsampwidth() == 2 and w.getnframes() > 0:
                return path
    except (wave.Error, EOFError):
        pass
    subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                    "-i", str(path), "-ac", "1", "-c:a", "pcm_s16le", str(output)], check=True)
    return output


def mouth_runs(path, fps=30, interval=0.08, threshold=0.12, half=False):
    """Return duration and contiguous (start_us, end_us, state) ranges.
    Frame-grid changes, normalized RMS, hysteresis and adjacent-run merging."""
    if not 1 <= fps <= 120 or not 0 < threshold < 1 or interval <= 0:
        raise ValueError("fps / threshold / mouth interval が不正")
    with wave.open(str(path), "rb") as w:
        rate, count, channels = w.getframerate(), w.getnframes(), w.getnchannels()
        if w.getsampwidth() != 2 or count == 0:
            raise ValueError("16bit PCM WAV が必要")
        pcm = w.readframes(count)
    step = max(1, round(interval * fps))
    duration = round(count * US / rate)
    bins = []
    frame = 0
    while round(frame * US / fps) < duration:
        a = round(frame * US / fps)
        b = min(duration, round((frame + step) * US / fps))
        i = round(a * rate / US) * channels * 2
        j = min(len(pcm), round(b * rate / US) * channels * 2)
        vals = list(struct.iter_unpack("<h", pcm[i:j]))
        rms = math.sqrt(sum(v[0] ** 2 for v in vals) / max(1, len(vals)))
        bins.append((a, b, rms))
        frame += step
    peak = max(120.0, max(x[2] for x in bins))
    state = "closed"
    runs = []
    for a, b, rms in bins:
        level = rms / peak
        if rms < 100 or level < threshold * (0.65 if state != "closed" else 1):
            state = "closed"
        elif half and level < max(threshold, 0.46):
            state = "half"
        else:
            state = "open"
        if runs and runs[-1][2] == state:
            runs[-1] = (runs[-1][0], b, state)
        else:
            runs.append((a, b, state))
    return duration, runs


def motion(character, effect_in, effect_out, in_us, out_us, t, duration):
    """Evaluate scene-level motion; clipping mouth runs must not restart it."""
    x, y, scale = (float(character.get(k, v)) for k, v in
                   (("x", 0), ("y", 0), ("scale", 1)))
    alpha = 1.0
    for effect, amount in ((effect_in, max(0, 1-t/in_us) if in_us else 0),
                           (effect_out, max(0, 1-(duration-t)/out_us) if out_us else 0)):
        if effect == "fade":
            alpha *= 1-amount
        elif effect in ("left", "right", "up", "down"):
            x += amount * {"left": -2, "right": 2}.get(effect, 0)
            y += amount * {"up": 2, "down": -2}.get(effect, 0)
        elif effect == "zoom":
            scale *= 1-0.75*amount
        elif effect == "pop":
            scale *= 1-0.8*amount + 0.35*math.sin(math.pi*amount)
    return {"alpha": alpha, "position_x": x, "position_y": y,
            "scale_x": scale, "scale_y": scale}


def srt_time(us):
    ms = round(us / 1000)
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def generate(config, project_dir, only_plan=False):
    c = config
    name = c["draft_name"].strip()
    if not name or name in (".", "..") or re.search(r'[<>:"/\\|?*]', name):
        raise ValueError("プロジェクト名に使えない文字があります")
    chars = c["characters"]
    if not chars or not c["lines"]:
        raise ValueError("キャラクターとセリフを登録してください")
    gap = seconds(c.get("gap", .15))
    if gap < 0:
        raise ValueError("gap は0以上")
    fps = int(c.get("fps", 30))
    def resolve(p):
        return (project_dir / p).resolve()
    from PIL import Image
    for character in chars.values():
        sizes = []
        for state in ("closed", "open", "half"):
            p = character.get(state)
            if not p and state == "half":
                continue
            if not p:
                raise ValueError("口閉じ・口開き画像が必要")
            with Image.open(resolve(p)) as im:
                sizes.append(im.size)
        if len(set(sizes)) != 1:
            raise ValueError("同一キャラの立ち絵は同じ画像サイズ・位置で用意してください")
        if float(character.get("scale", 1)) <= 0:
            raise ValueError("scale は正数")
    for line in c["lines"]:
        if line["character"] not in chars or not line["text"].strip():
            raise ValueError("キャラ名・セリフを確認してください")
        if any(line.get(k, "none") not in EFFECTS for k in ("in", "out")):
            raise ValueError("未知のアニメーション")
        if any(float(line.get(k, 0)) < 0 for k in ("in_seconds", "out_seconds")):
            raise ValueError("アニメーション秒数は0以上")
    import uuid
    assets = project_dir / "talkbun_output" / (name + "-" + uuid.uuid4().hex[:8])
    assets.mkdir(parents=True)
    plans = []
    cursor = 0
    for i, line in enumerate(c["lines"]):
        character = chars[line["character"]]
        output = assets / f"voice_{i+1:04}.wav"
        if line.get("audio"):
            source = to_wav(resolve(line["audio"]), output)
            if source != output:
                import shutil
                shutil.copyfile(source, output)
        else:
            voicevox(line["text"], character.get("speaker", 3), output)
        duration, runs = mouth_runs(output, fps, float(c.get("mouth_interval", .08)),
                                    float(c.get("threshold", .12)), bool(character.get("half")))
        if duration < US / fps:
            raise ValueError("音声が1フレーム未満です")
        # Reserve non-overlapping intro/outro time inside the line.
        fi = min(duration, seconds(line.get("in_seconds", 0))) if line.get("in", "none") != "none" else 0
        fo = min(duration-fi, seconds(line.get("out_seconds", 0))) if line.get("out", "none") != "none" else 0
        plans.append(dict(line, audio=str(output), start=cursor, duration=duration,
                          runs=runs, fade_in=fi, fade_out=fo))
        cursor += duration + (gap if i < len(c["lines"])-1 else 0)
    srt = "\n\n".join(f"{i+1}\n{srt_time(p['start'])} --> {srt_time(p['start']+p['duration'])}\n{p['text']}"
                      for i,p in enumerate(plans))
    (assets / "subtitles.srt").write_text(srt+"\n", encoding="utf-8")
    (assets / "timeline.json").write_text(json.dumps(plans, ensure_ascii=False, indent=2), encoding="utf-8")
    if only_plan:
        return assets
    import pycapcut as cc
    if not c["draft_folder"] or not resolve(c["draft_folder"]).is_dir():
        raise ValueError(f"CapCutの草稿フォルダを指定してください。SRT・音声は {assets} に生成済み")
    folder = cc.DraftFolder(str(resolve(c["draft_folder"])))
    script = folder.create_draft(name, int(c["width"]), int(c["height"]),
                                 fps=fps, allow_replace=False, maintrack_adsorb=False)
    script.add_track(cc.TrackType.video, "Background", relative_index=0)
    for idx, who in enumerate(chars):
        script.add_track(cc.TrackType.video, who, relative_index=idx+1)
    script.add_track(cc.TrackType.audio, "Voice")
    script.add_track(cc.TrackType.text, "Subtitles")
    if c.get("background"):
        bg = cc.VideoMaterial(str(resolve(c["background"])))
        script.add_segment(cc.VideoSegment(bg, cc.Timerange(0, min(cursor, bg.duration))), "Background")
    def image_segment(who, state, start, a, b, plan=None):
        if b <= a:
            return
        ch = chars[who]
        initial = motion(ch, "none", "none", 0, 0, 0, b-a)
        seg = cc.VideoSegment(str(resolve(ch[state])), cc.Timerange(start+a, b-a),
               clip_settings=cc.ClipSettings(transform_x=initial["position_x"],
                  transform_y=initial["position_y"], scale_x=initial["scale_x"], scale_y=initial["scale_y"]))
        if plan and (plan["fade_in"] or plan["fade_out"]):
            length = plan["duration"]
            fi, fo = plan["fade_in"], plan["fade_out"]
            times = {a,b}
            # Include transition boundaries plus samples for nonlinear pop.
            times.update(t for t in (fi, length-fo) if a<t<b)
            if "pop" in (plan.get("in"), plan.get("out")):
                step = max(1, US//fps)
                times.update(t for t in range(a+step,b,step)
                             if t<fi or t>length-fo)
            frames = [(t, motion(ch, plan.get("in","none"), plan.get("out","none"),
                                  fi,fo,t,length)) for t in sorted(times)]
            for prop in initial:
                if any(abs(v[prop]-initial[prop])>1e-8 for _,v in frames):
                    for t,v in frames:
                        seg.add_keyframe(getattr(cc.KeyframeProperty, prop), t-a, v[prop])
        script.add_segment(seg, who)
    # A character that exits stays hidden until its next speaking turn.
    visible = {who: bool(c.get("show_idle", True)) for who in chars}
    for who in chars:
        first = next((p for p in plans if p["character"] == who), None)
        if first and first["fade_in"]:
            visible[who] = False
    for idx, p in enumerate(plans):
        who, start, dur = p["character"], p["start"], p["duration"]
        ch = chars[who]
        script.add_segment(cc.AudioSegment(p["audio"], cc.Timerange(start,dur)), "Voice")
        color = ch.get("color", "#FFFFFF").lstrip("#")
        rgb = tuple(int(color[k:k+2],16)/255 for k in (0,2,4))
        text = cc.TextSegment(p["text"], cc.Timerange(start,dur),
                    style=cc.TextStyle(size=float(c.get("subtitle_size",8)), color=rgb,
                                       align=1, auto_wrapping=True, max_line_width=.9),
                    clip_settings=cc.ClipSettings(transform_y=float(c.get("subtitle_y",-.78))))
        script.add_segment(text, "Subtitles")
        for a,b,state in p["runs"]:
            image_segment(who,state,start,a,b,p)
        if c.get("show_idle", True):
            for other in chars:
                if other != who and visible[other]:
                    image_segment(other,"closed",start,0,dur)
        visible[who] = not bool(p["fade_out"])
        if idx < len(plans)-1 and gap:
            for other in chars:
                if visible[other] and (other == who or c.get("show_idle",True)):
                    image_segment(other,"closed",start+dur,0,gap)
    script.save()
    return assets


def gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, simpledialog
    import threading
    root = tk.Tk()
    root.title("Kneekura Talk Bun Club")
    root.geometry("1080x760")
    config = json.loads(json.dumps(DEFAULT, ensure_ascii=False))
    project = Path.cwd() / "talkbun.json"
    top = ttk.Frame(root, padding=10); top.pack(fill="x")
    fields = {}
    for idx,(key,label) in enumerate((("draft_name","草稿名"),("draft_folder","CapCut草稿フォルダ"),
                                    ("gap","セリフ間隔(秒)"),("fps","FPS"),
                                    ("subtitle_size","字幕サイズ"),("threshold","口パク感度"),
                                    ("background","背景動画・画像(任意)"))):
        row = idx//2; col = (idx%2)*3
        ttk.Label(top,text=label).grid(row=row,column=col,sticky="w",padx=4,pady=3)
        v = tk.StringVar(); fields[key]=v
        ttk.Entry(top,textvariable=v,width=32).grid(row=row,column=col+1,sticky="ew")
        if key in ("draft_folder","background"):
            def browse(k=key):
                result = filedialog.askdirectory() if k=="draft_folder" else filedialog.askopenfilename()
                if result: fields[k].set(result)
            ttk.Button(top,text="参照",command=browse).grid(row=row,column=col+2)
    idle = tk.BooleanVar()
    ttk.Checkbutton(top,text="発言していないキャラも表示",variable=idle).grid(row=4,column=0,columnspan=3,sticky="w")
    chars_box = ttk.LabelFrame(root,text="キャラクター登録",padding=8); chars_box.pack(fill="x",padx=10)
    names = tk.Listbox(chars_box,height=3,exportselection=False); names.pack(side="left",fill="x",expand=True)
    def refresh_chars():
        names.delete(0,"end")
        for key in config["characters"]: names.insert("end",key)
    def character_dialog():
        selected = names.curselection()
        old = names.get(selected[0]) if selected else None
        ch = config["characters"].get(old,{})
        win = tk.Toplevel(root); win.title("キャラクター編集"); win.transient(root); win.grab_set()
        vars = {}
        for i,(key,label,default) in enumerate((("name","名前",old or ""),("closed","口閉じPNG",""),
                    ("open","口開きPNG",""),("half","半開きPNG(任意)",""),("x","横位置",0),
                    ("y","縦位置",0),("scale","拡大率",.65),("color","字幕色","#FFFFFF"),
                    ("speaker","VOICEVOX話者ID",3))):
            v=tk.StringVar(value=ch.get(key,default)); vars[key]=v
            ttk.Label(win,text=label).grid(row=i,column=0,padx=5,pady=3)
            ttk.Entry(win,textvariable=v,width=45).grid(row=i,column=1)
            if key in ("closed","open","half"):
                def choose(var=v):
                    p=filedialog.askopenfilename(filetypes=[("画像","*.png *.webp *.jpg")])
                    if p: var.set(p)
                ttk.Button(win,text="参照",command=choose).grid(row=i,column=2)
        def apply():
            try:
                data={k:v.get() for k,v in vars.items()}
                key=data.pop("name").strip()
                if not key or (key!=old and key in config["characters"]): raise ValueError("名前が空または重複")
                for k in ("x","y","scale"): data[k]=float(data[k])
                data["speaker"]=int(data["speaker"])
                if not re.fullmatch(r"#[0-9A-Fa-f]{6}",data["color"]): raise ValueError("色は #RRGGBB")
                if old and old!=key:
                    del config["characters"][old]
                    for line in config["lines"]:
                        if line["character"]==old: line["character"]=key
                config["characters"][key]=data
                refresh_chars(); refresh_lines(); win.destroy()
            except Exception as e: messagebox.showerror("入力エラー",str(e),parent=win)
        ttk.Button(win,text="保存",command=apply).grid(row=10,column=1,pady=8)
    def add_char():
        names.selection_clear(0,"end"); character_dialog()
    ttk.Button(chars_box,text="追加",command=add_char).pack(side="left")
    ttk.Button(chars_box,text="編集",command=character_dialog).pack(side="left")
    def remove_char():
        sel=names.curselection()
        if not sel: return
        who=names.get(sel[0])
        if any(l["character"]==who for l in config["lines"]):
            messagebox.showerror("削除不可","セリフで使われています"); return
        del config["characters"][who]; refresh_chars()
    ttk.Button(chars_box,text="削除",command=remove_char).pack(side="left")
    frame=ttk.LabelFrame(root,text="セリフ・演出（上から順番に配置）",padding=8); frame.pack(fill="both",expand=True,padx=10,pady=8)
    columns=("character","text","audio","in","out")
    tree=ttk.Treeview(frame,columns=columns,show="headings",selectmode="browse")
    for key,label,width in zip(columns,("キャラ","字幕・セリフ","音声","登場","退場"),(100,420,170,100,100)):
        tree.heading(key,text=label); tree.column(key,width=width)
    bar=ttk.Scrollbar(frame,orient="vertical",command=tree.yview); tree.configure(yscrollcommand=bar.set)
    bar.pack(side="right",fill="y"); tree.pack(fill="both",expand=True)
    def refresh_lines():
        tree.delete(*tree.get_children())
        for i,l in enumerate(config["lines"]):
            tree.insert("","end",iid=str(i),values=(l["character"],l["text"],Path(l["audio"]).name if l.get("audio") else "VOICEVOX",
                       f"{l.get('in','none')} {l.get('in_seconds',0)}s",f"{l.get('out','none')} {l.get('out_seconds',0)}s"))
    def line_dialog(edit=False):
        sel=tree.selection()
        if edit and not sel: return
        i=int(sel[0]) if edit else None
        line=config["lines"][i] if edit else {}
        if not config["characters"]: return
        win=tk.Toplevel(root); win.title("セリフ編集"); win.transient(root); win.grab_set()
        vars={}
        for r,(key,label,default,options) in enumerate((
            ("character","キャラ",next(iter(config["characters"])),list(config["characters"])),
            ("text","セリフ","",None),("audio","WAV/音声（空ならVOICEVOX）","",None),
            ("in","登場","none",EFFECTS),("in_seconds","登場秒数",.3,None),
            ("out","退場","none",EFFECTS),("out_seconds","退場秒数",.3,None))):
            v=tk.StringVar(value=line.get(key,default)); vars[key]=v
            ttk.Label(win,text=label).grid(row=r,column=0,padx=5,pady=4)
            widget=ttk.Combobox(win,textvariable=v,values=options,state="readonly",width=45) if options else ttk.Entry(win,textvariable=v,width=48)
            widget.grid(row=r,column=1)
            if key=="audio":
                def choose():
                    p=filedialog.askopenfilename()
                    if p: vars["audio"].set(p)
                ttk.Button(win,text="参照",command=choose).grid(row=r,column=2)
        def apply():
            try:
                data={k:v.get() for k,v in vars.items()}
                if not data["text"].strip(): raise ValueError("セリフを入力してください")
                for k in ("in_seconds","out_seconds"):
                    data[k]=float(data[k])
                    if not math.isfinite(data[k]) or data[k]<0: raise ValueError("秒数は0以上")
                if edit: config["lines"][i]=data
                else: config["lines"].append(data)
                refresh_lines(); win.destroy()
            except Exception as e: messagebox.showerror("入力エラー",str(e),parent=win)
        ttk.Button(win,text="保存",command=apply).grid(row=8,column=1,pady=8)
    tree.bind("<Double-1>",lambda e:line_dialog(True))
    controls=ttk.Frame(root,padding=8); controls.pack(fill="x")
    ttk.Button(controls,text="セリフ追加",command=line_dialog).pack(side="left")
    def bulk_dialog():
        win=tk.Toplevel(root); win.title("台本一括入力"); win.transient(root); win.grab_set()
        ttk.Label(win,text="1行につき キャラ名: セリフ（音声はVOICEVOXで生成）").pack(padx=8,pady=8)
        editor=tk.Text(win,width=65,height=14); editor.pack(padx=8,pady=4)
        def apply():
            try:
                lines=[]
                for row in editor.get("1.0","end").splitlines():
                    if not row.strip(): continue
                    parts=re.split("[:：]",row,maxsplit=1)
                    if len(parts)!=2 or parts[0].strip() not in config["characters"] or not parts[1].strip():
                        raise ValueError("キャラ名またはセリフを確認: "+row)
                    lines.append({"character":parts[0].strip(),"text":parts[1].strip(),"audio":"",
                                  "in":"none","out":"none","in_seconds":.3,"out_seconds":.3})
                config["lines"].extend(lines); refresh_lines(); win.destroy()
            except Exception as e: messagebox.showerror("入力エラー",str(e),parent=win)
        ttk.Button(win,text="一括追加",command=apply).pack(pady=8)
    ttk.Button(controls,text="台本一括入力",command=bulk_dialog).pack(side="left")
    ttk.Button(controls,text="編集",command=lambda:line_dialog(True)).pack(side="left")
    def move(delta):
        sel=tree.selection()
        if not sel: return
        i=int(sel[0]); j=i+delta
        if 0<=j<len(config["lines"]):
            config["lines"][i],config["lines"][j]=config["lines"][j],config["lines"][i]
            refresh_lines(); tree.selection_set(str(j))
    def remove():
        sel=tree.selection()
        if sel: config["lines"].pop(int(sel[0])); refresh_lines()
    for label,cmd in (("上へ",lambda:move(-1)),("下へ",lambda:move(1)),("削除",remove)):
        ttk.Button(controls,text=label,command=cmd).pack(side="left")
    def sync():
        for key,v in fields.items():
            config[key]=float(v.get()) if key in ("gap","subtitle_size","threshold") else int(v.get()) if key=="fps" else v.get()
        config["show_idle"]=idle.get()
    def load_fields():
        for key,v in fields.items(): v.set(config.get(key,DEFAULT.get(key,"")))
        idle.set(config.get("show_idle",True)); refresh_chars(); refresh_lines()
    def save():
        nonlocal project
        try:
            sync()
            p=filedialog.asksaveasfilename(defaultextension=".json",initialfile=project.name,filetypes=[("Talk Bun","*.json")])
            if p:
                project=Path(p); project.write_text(json.dumps(config,ensure_ascii=False,indent=2),encoding="utf-8")
        except Exception as e: messagebox.showerror("保存失敗",str(e))
    def load():
        nonlocal project,config
        p=filedialog.askopenfilename(filetypes=[("Talk Bun","*.json")])
        if p:
            try:
                data=json.loads(Path(p).read_text(encoding="utf-8"))
                if not isinstance(data.get("characters"),dict) or not isinstance(data.get("lines"),list): raise ValueError("プロジェクト形式が不正")
                project=Path(p); config={**DEFAULT,**data}; load_fields()
            except Exception as e: messagebox.showerror("読込失敗",str(e))
    bottom=ttk.Frame(root,padding=10); bottom.pack(fill="x")
    ttk.Button(bottom,text="保存",command=save).pack(side="left")
    ttk.Button(bottom,text="読込",command=load).pack(side="left")
    status=tk.StringVar(value="準備完了"); ttk.Label(bottom,textvariable=status).pack(side="left",padx=10)
    import queue
    results=queue.Queue()
    def poll():
        try:
            ok,value=results.get_nowait()
        except queue.Empty:
            root.after(100,poll); return
        for b in buttons: b.configure(state="normal")
        status.set("完了" if ok else "失敗")
        (messagebox.showinfo if ok else messagebox.showerror)("生成結果",str(value))
    def run(plan):
        try: sync(); data=json.loads(json.dumps(config,ensure_ascii=False)); directory=project.parent
        except Exception as e: messagebox.showerror("入力エラー",str(e)); return
        for b in buttons: b.configure(state="disabled")
        status.set("生成中…")
        def worker():
            try: results.put((True,generate(data,directory,plan)))
            except Exception as e: results.put((False,e))
        threading.Thread(target=worker,daemon=True).start(); root.after(100,poll)
    buttons=[ttk.Button(bottom,text="素材・SRT生成",command=lambda:run(True)),
             ttk.Button(bottom,text="CapCut草稿生成",command=lambda:run(False))]
    for b in buttons: b.pack(side="right")
    load_fields(); root.mainloop()


def selftest():
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"test.wav"
        with wave.open(str(path),"wb") as w:
            w.setparams((1,2,8000,0,"NONE","not compressed"))
            data=[0]*1600+[int(10000*math.sin(i*.2)) for i in range(3200)]+[0]*1600
            w.writeframes(struct.pack("<"+"h"*len(data),*data))
        duration,runs=mouth_runs(path,25,.08,.12)
        assert duration==800000 and runs[0][0]==0 and runs[-1][1]==duration
        assert runs[0][2]==runs[-1][2]=="closed" and any(r[2]=="open" for r in runs)
        assert all(a[1]==b[0] for a,b in zip(runs,runs[1:]))
        assert motion({},"fade","fade",200000,200000,0,800000)["alpha"]==0
        assert motion({},"fade","fade",200000,200000,400000,800000)["alpha"]==1
        assert motion({},"fade","fade",200000,200000,800000,800000)["alpha"]==0
        assert srt_time(3_661_123_000)=="01:01:01,123"
    print("Self-test passed (mouth runs, motion, SRT).")


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("project",nargs="?",type=Path)
    parser.add_argument("--plan-only",action="store_true")
    parser.add_argument("--selftest",action="store_true")
    args=parser.parse_args()
    if args.selftest: selftest()
    elif args.project: print(generate(json.loads(args.project.read_text(encoding="utf-8")),args.project.resolve().parent,args.plan_only))
    else: gui()
