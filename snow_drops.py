import re
DROPS=frozenset(('野猪牙','野猪肉'))
def parse(lines):
    rows=[]
    for text in lines:
        for s in re.split(r'[·•．。，,;；、]+',re.sub(r'\s+','',text)):
            if not s or re.fullmatch(r'.?务要求[:：]?',s):continue
            m=re.fullmatch(r'(收集|击败|击杀|消灭)([一-龥]+)(\d+)/([1-9]\d*)',s)
            if not m:continue      # 噪声段（标题、空行）跳过，不要整块解析作废
            verb,name,cur,total=m.groups()
            # 用户规则：除「捕捉」外全部接取，收集类不再限定在 DROPS 白名单里。
            if any(v in name for v in ('捕捉','收集','捕获','击败','击杀','消灭')) or int(cur)>int(total):continue
            rows.append((verb,name,int(cur),int(total)))
    return rows
