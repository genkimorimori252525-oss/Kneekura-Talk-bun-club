"""Shared expression selection and animation preview."""
from pathlib import Path
import math

DEFAULT_EXPRESSION = "通常"

def expression_assets(character, name=DEFAULT_EXPRESSION):
    if name in ("", DEFAULT_EXPRESSION, None):
        return {k: character.get(k, "") for k in ("closed", "open", "half")}
    assets = character.get("expressions", {}).get(name)
    if not assets:
        raise ValueError(f"未登録の表情: {name}")
    return {k: assets.get(k, "") for k in ("closed", "open", "half")}

def validate_expressions(character, resolve):
    from PIL import Image
    size = None
    for name in [DEFAULT_EXPRESSION, *character.get("expressions", {})]:
        for state, path in expression_assets(character, name).items():
            if not path and state == "half":
                continue
            if not path:
                raise ValueError(f"{name}: {state} の画像がありません")
            with Image.open(resolve(path)) as im:
                if size is None:
                    size = im.size
                elif im.size != size:
                    raise ValueError("全表情・口差分の画像寸法を統一してください")

def expression_editor(parent, character):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    from copy import deepcopy
    data = deepcopy(character.get("expressions", {}))
    win = tk.Toplevel(parent); win.title("表情プリセット"); win.transient(parent); win.grab_set()
    tree = tk.Listbox(win,height=7,exportselection=False); tree.pack(fill="x",padx=10,pady=6)
    vars = {k: tk.StringVar() for k in ("name","closed","open","half")}
    def refresh():
        tree.delete(0,"end")
        for k in data: tree.insert("end", k)
    def select(event=None):
        if tree.curselection():
            name=tree.get(tree.curselection()[0]); vars["name"].set(name)
            for k in ("closed","open","half"): vars[k].set(data[name].get(k,""))
    tree.bind("<<ListboxSelect>>",select)
    form=ttk.Frame(win); form.pack(padx=10,pady=6)
    for i,(k,label) in enumerate((("name","表情名"),("closed","閉じ口"),("open","開き口"),("half","半開き(任意)"))):
        ttk.Label(form,text=label).grid(row=i,column=0)
        ttk.Entry(form,textvariable=vars[k],width=48).grid(row=i,column=1)
        if k!="name":
            def choose(key=k):
                p=filedialog.askopenfilename(parent=win,filetypes=[("画像","*.png *.webp *.jpg")])
                if p: vars[key].set(p)
            ttk.Button(form,text="参照",command=choose).grid(row=i,column=2)
    def upsert():
        n=vars["name"].get().strip()
        if not n or n==DEFAULT_EXPRESSION or not vars["closed"].get() or not vars["open"].get():
            messagebox.showerror("入力エラー","表情名と閉じ口・開き口が必要です（通常は予約名）",parent=win); return
        data[n]={k:vars[k].get() for k in ("closed","open","half")}; refresh()
    def remove():
        if tree.curselection():
            data.pop(tree.get(tree.curselection()[0])); refresh()
    buttons=ttk.Frame(win); buttons.pack(pady=8)
    ttk.Button(buttons,text="登録・更新",command=upsert).pack(side="left")
    ttk.Button(buttons,text="削除",command=remove).pack(side="left")
    def done():
        character["expressions"]=data; win.destroy()
    ttk.Button(buttons,text="確定",command=done).pack(side="left")
    ttk.Button(buttons,text="キャンセル",command=win.destroy).pack(side="left")
    refresh(); parent.wait_window(win)
