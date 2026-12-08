import re
DROPS=frozenset(('野猪牙','野猪肉'))
def parse(lines):
    rows=[]
    for text in lines:
        for s in re.split(r'[·•．。，,;；、]+',re.sub(r'\s+','',text)):
            if not s or re.fullmatch(r'.?务要求[:：]?',s):continue
            m=re.fullmatch(r'(收集|击败|击杀|消灭)([一-龥]+)(\d+)/([1-9]\d*)',s)
            if not m:return []
            verb,name,cur,total=m.groups()
            if (verb=='收集' and name not in DROPS) or any(v in name for v in ('捕捉','收集','捕获','击败','击杀','消灭')) or int(cur)>int(total):return []
            rows.append((verb,name,int(cur),int(total)))
    return rows
