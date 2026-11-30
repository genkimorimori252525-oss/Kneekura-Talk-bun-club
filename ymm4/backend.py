"""YMM4 adapters: official CSV and editable-media bundle for ymm4MCP."""
import csv
import hashlib
import json
import math
from pathlib import Path
import uuid

US=1_000_000

def write_script(config, project_dir):
    if not config.get("lines"): raise ValueError("セリフを登録してください")
    folder=project_dir/"talkbun_output"/("ymm4-script-"+uuid.uuid4().hex[:8])
    folder.mkdir(parents=True)
    return _csv(config,folder)

def _csv(config, folder):
    path=folder/"ymm4_script.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer=csv.writer(f)
        for line in config["lines"]:
            who=line["character"]
            if who not in config["characters"] or not line["text"].strip() or who.startswith("#"):
                raise ValueError("YMM4台本のキャラ名・セリフを確認")
            writer.writerow([who,line["text"]])
    return path

def write_bundle(config, plans, assets, directory, motion):
    """Create absolute-path EditPlan plus PNG animation samples and editable WAV/SRT.
    No unsupported transparent-video codec or guessed .ymmp schema.
    Only the actual intro/outro is sampled per frame; static holds are merged.
    """
    from PIL import Image, ImageDraw, ImageFont
    from common.expressions import expression_assets
    fps=int(config.get("fps",30)); width=int(config.get("width",1920)); height=int(config.get("height",1080))
    if width<=0 or height<=0 or not 1<=fps<=120: raise ValueError("解像度またはFPSが不正")
    chars=config["characters"]; layers={who:i+1 for i,who in enumerate(chars)}
    media=assets/"ymm4_frames"; media.mkdir()
    _csv(config,assets)
    cache={}; source_cache={}; items=[]; warnings=[]
    def frame(us): return round(us*fps/US)
    def add(kind,layer,a,b,**kwargs):
        if b>a:
            items.append(dict(id=f"item-{len(items)+1:06}",type=kind,layer=layer,frame=a,length=b-a,**kwargs))
    def image(who,expression,state,props):
        ch=chars[who]; p=expression_assets(ch,expression)[state]
        key=(p,*[round(props[k],5) for k in ("alpha","position_x","position_y","scale_x","scale_y")])
        if key in cache: return cache[key]
        source=(directory/p).resolve()
        if source not in source_cache:
            with Image.open(source) as im: source_cache[source]=im.convert("RGBA")
        sprite=source_cache[source]
        factor=min(width/sprite.width,height/sprite.height)*max(.001,props["scale_x"])
        sprite=sprite.resize((max(1,round(sprite.width*factor)),max(1,round(sprite.height*factor))),Image.Resampling.BILINEAR)
        if props["alpha"]<1: sprite.putalpha(sprite.getchannel("A").point(lambda a:round(a*props["alpha"])))
        canvas=Image.new("RGBA",(width,height))
        x=round(width*(1+props["position_x"])/2-sprite.width/2)
        y=round(height*(1-props["position_y"])/2-sprite.height/2)
        canvas.alpha_composite(sprite,(x,y))
        path=media/(hashlib.sha256(repr(key).encode()).hexdigest()[:24]+".png")
        canvas.save(path)
        cache[key]=str(path.resolve()); return cache[key]
    def emit(who,exp,state,a,b,p=None):
        if b<=a: return
        ch=chars[who]
        if not p or not(p["fade_in"] or p["fade_out"]):
            path=image(who,exp,state,motion(ch,"none","none",0,0,0,1))
            add("image",layers[who],a,b,source=path); return
        start=p["start"]; dur=p["duration"]; fi=p["fade_in"]; fo=p["fade_out"]
        # Sample only changing portions. Group identical PNGs.
        prev=None; first=a
        for fr in range(a,b):
            t=min(dur,max(0,round(fr*US/fps)-start))
            props=motion(ch,p.get("in","none"),p.get("out","none"),fi,fo,t,dur)
            path=image(who,exp,state,props)
            if prev is not None and path!=prev:
                add("image",layers[who],first,fr,source=prev); first=fr
            prev=path
        if prev is not None: add("image",layers[who],first,b,source=prev)
    visible={who:bool(config.get("show_idle",True)) for who in chars}
    for who in chars:
        first=next((p for p in plans if p["character"]==who),None)
        if first and first["fade_in"]: visible[who]=False
    exps={who:"通常" for who in chars}
    for i,p in enumerate(plans):
        who=p["character"]; a=frame(p["start"]); b=frame(p["start"]+p["duration"])
        end_gap=frame(plans[i+1]["start"]) if i+1<len(plans) else b
        exps[who]=p.get("expression","通常")
        add("audio",len(chars)+1,a,b,source=str(Path(p["audio"]).resolve()))
        add("subtitle",len(chars)+2,a,b,text=p["text"])
        for x,y,state in p["runs"]:
            emit(who,exps[who],state,frame(p["start"]+x),frame(p["start"]+y),p)
        if config.get("show_idle",True):
            for other in chars:
                if other!=who and visible[other]: emit(other,exps[other],"closed",a,b)
        visible[who]=not bool(p["fade_out"])
        for other in chars:
            if visible[other] and (other==who or config.get("show_idle",True)):
                emit(other,exps[other],"closed",b,end_gap)
    if config.get("background"):
        bg=(directory/config["background"]).resolve()
        if not bg.is_file(): raise FileNotFoundError(bg)
        kind="image" if bg.suffix.lower() in (".png",".jpg",".jpeg",".webp",".bmp") else "video"
        add(kind,0,0,frame(plans[-1]["start"]+plans[-1]["duration"]),source=str(bg))
    # Upstream EditPlan permits at most 1000 items. Keep absolute frame positions
    # and use numbered batches when longer projects exceed that limit.
    for index in range(0,len(items),950):
        batch=index//950+1
        plan={"project":{"fps":fps,"width":width,"height":height},
              "scenes":[{"id":f"talkbun-{batch}","items":items[index:index+950]}]}
        filename="ymm4_edit_plan.json" if len(items)<=950 else f"ymm4_edit_plan_{batch:03}.json"
        (assets/filename).write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding="utf-8")
    (assets/"YMM4_IMPORT.txt").write_text(
        "ymm4_script.csv: YMM4標準の台本読み込み（キャラ登録済みの場合）。\n"
        "ymm4_edit_plan.json: ymm4MCPのplan_edit/apply_edit用。空の新規プロジェクトで解像度・FPSを一致させて適用。分割ファイルは番号順に同じプロジェクトへ適用。\n"
        "アニメーションは透過PNGの連続クリップ、字幕と音声は別アイテム。字幕スタイルはYMM4で調整。\n"
        "背景動画は元尺より長い場合に読み込みが失敗する可能性あり。\n"
        "ソースの画像・音声・フォルダを移動しないでください。\n",encoding="utf-8")
    return assets
