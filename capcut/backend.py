"""CapCut draft adapter."""

US=1_000_000
def seconds(n): return round(float(n)*US)

def export_draft(c, plans, assets, project_dir, motion, expression_assets):
    chars=c["characters"]; fps=int(c.get("fps",30)); gap=seconds(c.get("gap",.15))
    cursor=plans[-1]["start"]+plans[-1]["duration"]
    def resolve(p): return (project_dir/p).resolve()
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
    def image_segment(who, state, start, a, b, plan=None, expression="通常"):
        if b <= a:
            return
        ch = chars[who]
        initial = motion(ch, "none", "none", 0, 0, 0, b-a)
        seg = cc.VideoSegment(str(resolve(expression_assets(ch, expression)[state])), cc.Timerange(start+a, b-a),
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
    expressions = {who: "通常" for who in chars}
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
        expressions[who] = p.get("expression","通常")
        for a,b,state in p["runs"]:
            image_segment(who,state,start,a,b,p,expressions[who])
        if c.get("show_idle", True):
            for other in chars:
                if other != who and visible[other]:
                    image_segment(other,"closed",start,0,dur,expression=expressions[other])
        visible[who] = not bool(p["fade_out"])
        if idx < len(plans)-1 and gap:
            for other in chars:
                if visible[other] and (other == who or c.get("show_idle",True)):
                    image_segment(other,"closed",start+dur,0,gap,expression=expressions[other])
    script.save()
    return assets

