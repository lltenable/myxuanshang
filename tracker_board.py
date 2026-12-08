"""赏金榜接单编排（复用 bounty.py 的界面函数）。不保存任务图像指纹。"""
import re

import bounty
import ocr

LINKS = bounty.CHAT_LINKS

class UncertainReceipt(RuntimeError):
    """接取后没有新鲜、明确的反馈；停止而不追加点击。"""

FULL_PATTERNS = (
    re.compile(r"(已达到|达到|接取).{0,12}(上限|满额|最大数量)"),
    re.compile(r"(上限|满额).{0,12}(已满|已达到|不能再接)"),
)
SUCCESS_PATTERNS = (
    re.compile(r"接取成功"), re.compile(r"成功接取"), re.compile(r"已接取"),
    re.compile(r"已加入任务"),
)

def _explicit_full(text):
    return any(p.search(text) for p in FULL_PATTERNS)

def _fresh_match(patterns, before, after):
    """只认可本轮反馈新增文本中的命中，避免旧 toast 被反复消费。"""
    if not after or after == before:
        return False
    # 反馈为滚动聊天/系统日志时，裁掉仍然存在的旧内容前缀。
    fresh = after[len(before):] if before and after.startswith(before) else after
    return any(p.search(fresh) for p in patterns)

def _read_feedback(frame):
    return " ".join(text for _y, text in ocr.read_lines(frame, (300, 90, 1320, 800)))

def _eligible_rows(frame):
    entries, eligible, skipped = bounty.board_rows(frame), [], 0
    import re
    for row in entries:
        box=(row[2],row[3]); kills,captures=bounty.row_kills(frame,box)
        text=' '.join(t for y,t in ocr.read_lines(frame,bounty.BOARD_LIST) if row[0]-6 <= y <= row[3]+6)
        # OCR fallback is conservative: capture text always excludes; a positive
        # kill count is only a prefilter, detail_kills/detail_captures remains final.
        if not captures and ('捕捉' not in text and '捕获' not in text):
            nums=[(int(cur),int(total)) for cur,total in re.findall(r'(\d+)\s*/\s*(\d+)',text)]
            if nums: kills=max(kills,max(total for cur,total in nums if total>0))
        if kills>0 and captures==0 and not any(x in text for x in ('捕捉','捕获','捕抓')): eligible.append(row)
        else: skipped+=1
    return entries, eligible, skipped

def _excluded_requirements(parts):
    parts=[seg for s in parts for seg in re.split(r'[•·。,.，．、;；]+',re.sub(r'\s','',s)) if seg]
    parts=[s for s in parts if s and not re.fullmatch(r'.?务要求[:：]?',s)]
    from snow_drops import DROPS
    if any(s.startswith('收集'+item) for item in DROPS for s in parts):return False
    return bool(parts) and all(re.fullmatch(r'(捕捉|捕获|收集)(?!.*(?:击杀|击败|消灭|捕捉|捕获|收集))[一-龥]+\d+/[1-9]\d*',s) for s in parts)

def confirmed_exclusions(device,frame,entries,eligible,report=None):
    lines=ocr.read_lines(frame,bounty.BOARD_LIST)
    for row in entries:
        title=ocr.line_for(lines,row[0],row[1]) or ''
        if not title:return False
        if row not in eligible:
            parts=[s for y,s in lines if row[2]-5<=y<=row[3]+5]
            if _excluded_requirements(parts):continue
            if report:report('summary_incomplete',name=title,text=parts,counts=list(bounty.row_kills(frame,(row[2],row[3]))))
            # Truncated or compound summary: inspect the same row's detail.
        detail=bounty.select_row(device,row)
        head=''.join(s for _,s in ocr.read_lines(detail,bounty.DETAIL_HEAD))
        actual=_norm(head).removeprefix('悬赏')
        parts=[s for _,s in ocr.read_lines(detail,bounty.DETAIL_REQ)]
        if not _excluded_requirements(parts) and hasattr(detail,'text_lines') and bounty.detail_kills(detail)[0]==0:
            reread=[s for _,s in ocr.read_lines(detail,(800,428,1310,580),scale=2)]
            bands=detail.text_lines(bounty.DETAIL_REQ)
            if (_excluded_requirements(reread) and len(reread)==len(bands)
                    and not any(t in s for s in parts for t in ('击杀','击败','消灭'))):
                parts=reread
        valid=(bounty.board_open(detail) and bool(actual) and actual==_norm(title) and _excluded_requirements(parts))
        if report:report('detail_exclusion',name=title,detail_title=head,requirements=parts,confirmed=bool(valid))
        if not valid:return False
    return bool(entries)

def _norm(text):
    return re.sub(r'[^一-龥]', '', text)

def _titles(frame):
    if bounty.in_battle(frame) or bounty.board_open(frame) or bounty.map_open(frame) or bounty.dialog_detail_open(frame): return []
    heads=[r for r in bounty.tracker_rows(frame) if r['kind']=='head']
    if not heads:return []
    lines=ocr.read_lines(frame,(0,0,1600,900))
    return [_norm(t) for r in heads for y,t in lines if r['y0']-4<=y<=r['y0']+4 and _norm(t)]

def list_edges(frame):
    import cv2
    gray=cv2.cvtColor(frame.crop(bounty.BOARD_LIST),cv2.COLOR_RGB2GRAY)
    return cv2.Canny(gray,55,140)>0

def edge_delta(a,b):
    import numpy as np
    return float(np.count_nonzero(a^b)/max(1,np.count_nonzero(a|b)))

def _ensure_board(device):
    frame = device.screen()
    if not bounty.board_open(frame):
        frame = bounty.open_board(device)
    return frame

def fill(device, *, capacity=25, report=None, prepared=False):
    """准备队伍链接并接击杀悬赏，返回 loop 兼容结果 accepted/empty/full。"""
    if capacity < 0:
        raise ValueError("capacity must be non-negative")
    if not prepared: bounty.chat_ready(device)
    bounty.open_board(device)

    accepted = 0
    while accepted < capacity:
        frame = _ensure_board(device)
        entries, eligible, _skipped = _eligible_rows(frame)
        if report and entries:
            board_lines=ocr.read_lines(frame,bounty.BOARD_LIST)
            for row in entries:
                words=[t for y,t in board_lines if row[0]-6<=y<=row[3]+6]
                report('board_row',row=list(row),text=words,prefilter='inspect_detail' if row in eligible else 'skip',counts=list(bounty.row_kills(frame,(row[2],row[3]))))
        def refresh_excluded():
            if not confirmed_exclusions(device,frame,entries,eligible,report):
                if not accepted:raise UncertainReceipt('未逐行确认纯捕捉/收集，不刷新')
                if report:report('partial_fill_preserved',accepted_this_fill=accepted,reason='unresolved_remaining_rows')
                bounty.close_board(device)
                device.wait(lambda f:not bounty.board_open(f) and not f.ui('flag-blue-icon',bounty.FLAG_DIALOG,12) and bounty.chat_visible(f) and bool(bounty.tracker_rows(f)),seconds=12)
                if report:report('partial_fill_hud_verified',accepted_this_fill=accepted)
                return 'accepted'
            try:
                bounty.refresh_board(device)
            except RuntimeError as exc:
                # The refresh may already have spent a flag: never repeat the tap.
                failed=device.screen()
                if report: report('refresh_unconfirmed', accepted_this_fill=accepted, error=str(exc),
                    blue=failed.ui('flag-blue-icon',bounty.FLAG_DIALOG,12), green=failed.green(bounty.FLAG_BTN),
                    stock_text=ocr.read_lines(failed,(750,155,1300,354)), cost_text=ocr.read_lines(failed,(788,680,1270,765)),
                    board_difference=edge_delta(list_edges(frame),list_edges(failed)))
                if not accepted: raise
                bounty.close_board(device)
                device.wait(lambda f:not bounty.board_open(f) and not f.ui('flag-blue-icon',bounty.FLAG_DIALOG,12) and bounty.chat_visible(f) and bool(bounty.tracker_rows(f)),seconds=12)
                if report: report('partial_fill_hud_verified',accepted_this_fill=accepted)
                return 'accepted'
            return None
        if entries and not eligible:
            result=refresh_excluded()
            if result:return result
            continue
        if not entries:
            if report: report('board_exhausted',reason='no_visible_rows',accepted_this_fill=accepted)
            bounty.close_board(device)
            return 'accepted' if accepted else 'empty'

        before=None
        def snapshot(q):
            nonlocal before
            f=device.screen()
            if not bounty.board_open(f): raise UncertainReceipt('取基准时赏金榜不可见')
            before=list_edges(f)
            if report: report('accept_baseline',name=q.get('name'),box=list(bounty.BOARD_LIST))
        try:
            quest=bounty.accept(device,frame,before_accept=snapshot,candidate_rows=eligible)
        except bounty.NoCandidate as exc:
            if report: report('board_exhausted',reason='candidate_check_failed',visible_rows=len(entries),candidate_rows=len(eligible),accepted_this_fill=accepted,detail=ocr.read_lines(device.screen(),bounty.DETAIL_REQ),message=str(exc))
            result=refresh_excluded()
            if result:return result
            continue
        if before is None: raise UncertainReceipt('缺少点击前榜单基准')
        prev=None
        for i in range(8):
            f=device.screen()
            if not bounty.board_open(f): prev=None;continue
            now=list_edges(f)
            if prev is not None and edge_delta(prev,now)<.025:
                score=edge_delta(before,now);changed=score>.075
                if report:report('accept_receipt',name=quest.get('name'),method='board_list_edges',difference=score,confirmed=changed)
                break
            prev=now
        else: raise UncertainReceipt('赏金榜未稳定，无有效比较帧')
        if not changed:
            bounty.close_board(device);return 'full'
        accepted+=1
        if accepted >= capacity:
            bounty.close_board(device)
            return "accepted"
        # 每次接取前下一轮都会重新读当前屏并确认榜单仍然打开。
    bounty.close_board(device)
    return "accepted"

__all__ = ["LINKS", "UncertainReceipt", "fill"]
