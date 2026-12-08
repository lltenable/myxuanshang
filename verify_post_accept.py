"""接续同一轮已经确认四单的实机日志；未有新接单动作时才允许启动。"""
import sys, json, time, msvcrt
from pathlib import Path
from datetime import datetime
import bounty, tracker_board

def main(folder):
    base=Path(folder); path=base/'events.jsonl'; events=[json.loads(x) for x in path.read_text(encoding='utf-8').splitlines()]; sys.stdout.reconfigure(encoding='utf-8')
    if [e['count'] for e in events if e['event']=='delivery_confirmed']!=[1,2,3,4] or any(e['event'] in ('post_accept_resume','delivery_voided','accept_receipt') for e in events):raise ValueError('续接证据不满足')
    lock=(base.parent/'ld4-exclusive.lock').open('r+b');msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1);end=time.monotonic()+120
    class Limited(bounty.Device):
        passive_battle=True
        def cmd(self,s):
            if time.monotonic()>end:raise TimeoutError('接单限时结束')
            return super().cmd(s)
    d=Limited(4)
    with path.open('a',encoding='utf-8',buffering=1) as out:
        def emit(kind,**kw):
            img=base/(kind+'.png');d.evidence(img);line=json.dumps(dict(time=datetime.now().astimezone().isoformat(),event=kind,image=str(img),**kw),ensure_ascii=False);print(line,flush=True);print(line,file=out,flush=True)
        d.screen();emit('post_accept_resume');
        try:
            result=tracker_board.fill(d,capacity=1,report=emit,prepared=True)
            if result!='accepted':raise RuntimeError(result)
            emit('success',delivered=4,accepted_after_four=1);return 0
        except Exception as e:emit('post_accept_stopped',error=str(e));return 1
        finally:lock.close()
if __name__=='__main__':raise SystemExit(main(sys.argv[1]))
