"""Read visible manual bounty tasks and per-objective states."""
from __future__ import annotations
import re
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
import cv2,numpy as np
from PIL import Image
from vision import Frame
import ocr,bounty
TRACK=(1325,220,1590,716); TRACK_TEXT_X=1332; TRACK_ROW0=236; TRACK_PITCH=34.5; TRACK_MAX_ROWS=14; TRACK_BG=(1540,1588); TRACK_BG_MAX=135
TASK_WORDS=("消灭矮人","巨峰神子","獠牙之主","前往消灭","环保使者","捣乱的动物","又是光舞幻蝶","还是光舞幻蝶","野兽骚动")
CAPTURE_WORDS=("捕捉","捕获","捕抓","捉拿")
NPC_BY_NAME={"东玄守卫队长":"npc_dongxuan","仙朵拉守卫队长":"npc_xianduola","精灵治安官":"npc_jingling","杂货店老板":"npc_zahuo","酒店老板":"npc_jiudian"}
MONSTER_SCENE=dict(bounty.MONSTER_SCENE); ROOT=Path(__file__).resolve().parent; TEMPLATE_DIR=ROOT/"templates"/"tracker"; MATCH_MIN=.80; MATCH_MARGIN=.20
@lru_cache(maxsize=64)
def _template(name):
 with Image.open(TEMPLATE_DIR/f"{name}.png") as im: return np.asarray(im.convert("L"))
def _red_mask(rgb):
 r,g,b=rgb[...,0],rgb[...,1],rgb[...,2]
 return ((r>150)&(g<110)&(b<110)).astype(np.uint8)*255
def _match_tracker_monster(frame,box):
 x0,y0,x1,y1=box; mask=_red_mask(frame.crop(box)); scores=[]
 for name,scene in MONSTER_SCENE.items():
  try: tpl=_template(name)
  except FileNotFoundError: continue
  if mask.shape[0]<tpl.shape[0] or mask.shape[1]<tpl.shape[1]: continue
  mat=cv2.matchTemplate(cv2.GaussianBlur(mask.astype(np.float32),(3,3),0),cv2.GaussianBlur(tpl.astype(np.float32),(3,3),0),cv2.TM_CCOEFF_NORMED); _mn,mx,_mp,pt=cv2.minMaxLoc(mat); scores.append((float(mx),name,scene,(x0+pt[0],y0+pt[1])))
 scores.sort(reverse=True)
 if not scores or scores[0][0]<MATCH_MIN: return None,scores
 if len(scores)>1 and scores[0][0]-scores[1][0]<MATCH_MARGIN: return None,scores
 return scores[0],scores
PROGRESS=re.compile(r"(\d+)\s*/\s*(\d+)")
def _clean(text): return re.sub(r"[^一-龥]","",text)
def _known(text):
 text=text.replace(" ","").replace("坯保使者","环保使者").replace("冗里詳蜂","九里弹蜂").replace("蜂和雪鱼","蜂和雪鼠")
 if any(w in text for w in CAPTURE_WORDS): return None
 return next((w for w in sorted((*TASK_WORDS,*MONSTER_SCENE),key=len,reverse=True) if w in text),None)
def _line(lines,y0,y1): return next((text for y,text in lines if y0-8<=y<=y1+8),"")
def _rows(frame):
 rows=[]
 for i in range(TRACK_MAX_ROWS):
  y=int(round(TRACK_ROW0+i*TRACK_PITCH))
  if y+22>TRACK[3] or frame.crop((TRACK_BG[0],y-3,TRACK_BG[1],y+22)).max()>TRACK_BG_MAX: break
  band=(TRACK_TEXT_X,y-3,TRACK[2],y+22); spans=frame.text_lines(band,rel=80); runs=frame.glyph_runs(band,rel=80)
  if not spans: continue
  y0,y1=spans[0][0],spans[-1][1]; box=(TRACK[0],y0,TRACK[2],y1); red=frame.red_text(box,ratio=.01); yellow=frame.yellow_text(box,ratio=.01); gap=runs[1][0]-runs[0][1] if len(runs)>1 else 0
  rows.append(dict(y0=y0,y1=y1,kind="sub" if gap>=5 or red or yellow else "head",red=red,yellow=yellow))
 return rows
def _objective_status(text,visual_done=False):
 if visual_done or "完成" in text: return "done",None
 m=PROGRESS.search(text.replace("／","/"))
 if m:
  cur,total=map(int,m.groups()); return ("done" if total>0 and cur>=total else "pending"),dict(current=cur,total=total)
 return "unknown",None
def _monster_from_text(text):
 clean=_clean(text); aliases={"蝇老":"苍蝇老虎","苍老蘑":"苍蝇老虎","伐不矮":"伐木矮人","伐沐矮人":"伐木矮人","鸺乱的野兽":"野兽骚动","乱的野兽":"野兽骚动"}
 for typo,name in aliases.items():
  if typo in clean: return name,MONSTER_SCENE.get(name)
 for name,scene in MONSTER_SCENE.items():
  if name in clean: return name,scene
 return None,None
def _identify_monster(frame,box,text):
 # 先用裁剪好的整块模板库认（实机帧实测 0.92~0.99），认不出再退回旧逻辑。
 try:
  import tracker_lib
  name,scene,score=tracker_lib.identify_box(frame,box)
  if name: return name,scene
 except Exception: pass
 hit,_=_match_tracker_monster(frame,box)
 if hit: return hit[1],hit[2]
 scores=[]
 for name,tpl in bounty.MONSTER_TEMPLATES.items():
  if not tpl or not MONSTER_SCENE.get(name): continue
  try:
   try: hit=frame.find(tpl,box,thr=.80,rel=10)
   except TypeError: hit=frame.find(tpl,box,thr=.80)
  except (FileNotFoundError,AttributeError): continue
  if hit and hasattr(hit,"score"): scores.append((hit.score,name,MONSTER_SCENE[name]))
 scores.sort(reverse=True)
 if scores and (len(scores)==1 or scores[0][0]-scores[1][0]>=.20): return scores[0][1],scores[0][2]
 return _monster_from_text(text)
def _npc_in(text):
 if any(w in text for w in CAPTURE_WORDS): return None
 compact=_clean(text)
 for verb in ("寻找","找","前往","到达"):
  if compact.startswith(verb): compact=compact[len(verb):]
 exact=[key for label,key in NPC_BY_NAME.items() if label in compact]
 if len(exact)==1: return exact[0]
 if len(compact)<4: return None
 ranked=sorted(((SequenceMatcher(None,compact,label).ratio(),key,label) for label,key in NPC_BY_NAME.items()),reverse=True)
 if ranked and ranked[0][0]>=.58 and (len(ranked)==1 or ranked[0][0]-ranked[1][0]>=.08): return ranked[0][1]
 return None
def _task_record(name,objectives,npc=None,complete=None):
 objs=[dict(monster=o.get("monster"),scene=o.get("scene"),progress=o.get("progress"),status=o["status"]) for o in objectives]; pending=next((o for o in objs if o["status"]=="pending"),None); unknown=any(o["status"]=="unknown" for o in objs); ready=bool(npc and complete is True and not unknown)
 return dict(name=name or (objs[0]["monster"] if objs and objs[0]["monster"] else "未知任务"),npc=npc,monster=pending["monster"] if pending else next((o["monster"] for o in objs if o["monster"]),None),scene=pending["scene"] if pending else None,progress=pending["progress"] if pending else None,status=pending["status"] if pending else "unknown" if unknown or complete is None else "done",ready=ready,objectives=objs,objectives_complete=complete)
class TrackerReader:
 def __init__(self,ocr_lines=None): self.ocr_lines=ocr_lines or (lambda frame,box: ocr.read_lines_safe(frame,box))
 def scan(self,frame)->list[dict]:
  frame=frame if isinstance(frame,Frame) or all(hasattr(frame,n) for n in ("crop","text_lines","glyph_runs","red_text","yellow_text")) else Frame(frame)
  lines=self.ocr_lines(frame,TRACK) or []; rows=_rows(frame); out=[]; task=None
  def start(text):
   name=_known(text); mon,scene=_monster_from_text(text)
   return {"name":name or mon or text.strip() or None,"known":bool(name or mon),"capture":any(w in text for w in CAPTURE_WORDS),"npc":None,"objs":[],"head_monster":mon,"head_scene":scene}
  def flush():
   nonlocal task
   if task is None or task["capture"]: task=None; return
   objs=task["objs"]; states=[o["status"] for o in objs]; has_pending="pending" in states; has_unknown="unknown" in states
   complete=False if has_pending else None if has_unknown else all(s=="done" for s in states) if states else (True if task["npc"] and task["known"] else None)
   active=next((o for o in objs if o["status"]=="pending"),None)
   out.append(dict(name=task["name"] or "未知任务",npc=task["npc"],monster=active["monster"] if active else next((o["monster"] for o in objs if o["monster"]),task["head_monster"]),scene=active["scene"] if active else None,progress=active["progress"] if active else None,status="pending" if active else "unknown" if has_unknown or complete is None else "done",ready=bool(task["npc"] and complete is True and not has_pending and not has_unknown),objectives=[dict(o) for o in objs],objectives_complete=complete)); task=None
  for row in rows:
   text=_line(lines,row["y0"],row["y1"])
   if row["kind"]=="head": flush(); task=start(text); continue
   if task is None: task={"name":None,"known":False,"capture":False,"npc":None,"objs":[],"head_monster":None,"head_scene":None}
   if any(w in text for w in CAPTURE_WORDS): task["capture"]=True; continue
   if task["capture"]: continue
   box=(TRACK[0],row["y0"],TRACK[2],row["y1"])
   if row["yellow"]:
    zoom="".join(t for _,t in ocr.read_lines(frame,(TRACK[0],max(TRACK[1],row["y0"]-2),TRACK[2],min(TRACK[3],row["y1"]+3)),scale=6)); npc=_npc_in(text) or _npc_in(zoom)
    if npc and task["known"]: task["npc"]=npc
    continue
   from snow_drops import DROPS
   drop_match=re.fullmatch(r'[·•.。]*(?:收集)?(野猪牙|野猪肉)[（(]?(\d+)/([1-9]\d*)[)）]?',text.replace(' ','').replace('／','/'))
   if drop_match and int(drop_match[2])<=int(drop_match[3]):
    item,cur,total=drop_match.groups();cur,total=int(cur),int(total)
    task['objs'].append(dict(kind='drop',item=item,monster=None,scene='bingshi',progress=dict(current=cur,total=total),status='done' if cur==total else 'pending'));continue
   if not row["red"]:
    # 目标完成后这一行会变成完成态颜色（绿/白，不再是红），
    # 但它依然是目标行：只有明确显示「完成」才继续解析，
    # 否则「已完成」永远读不到，ready 恒为 False，永远不交付。
    if "完成" not in text: continue
   done=False
   try: done=hasattr(frame,"find") and frame.find("tracker_wancheng",box,thr=.70) is not None
   except (FileNotFoundError,TypeError): pass
   status,progress=_objective_status(text,done); monster,scene=_identify_monster(frame,box,text)
   if monster is None and task["head_monster"]: monster,scene=task["head_monster"],task["head_scene"]
   task["objs"].append(dict(monster=monster,scene=scene,progress=progress,status=status))
  flush(); return out
def scan(frame)->list[dict]: return TrackerReader().scan(frame)