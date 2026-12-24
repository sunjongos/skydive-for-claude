"""Local Windows opt-in direction display. No screen/voice capture, file, socket or app control."""
import argparse,ctypes,os,secrets,time
from ctypes import wintypes as wt
LABELS=('clear','nw','n','ne','w','center','e','sw','s','se','pause','stop')
NAME='Local\\SkydiveGuide43'
MAGIC=0x534b5934
VIEWER_LABELS=LABELS+('first_photo','last_photo')

def send(label, name=NAME):
    labels=VIEWER_LABELS if name==r'Local\SkydiveViewer6' or name.startswith(NAME+'Test') else LABELS
    if label not in labels or os.name!='nt':
        return 'unavailable'
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    def api(func,result,*args):
        f=getattr(k,func)
        f.restype=result
        f.argtypes=args
        return f
    openmap=api('OpenFileMappingW',wt.HANDLE,wt.DWORD,wt.BOOL,wt.LPCWSTR)
    mapview=api('MapViewOfFile',ctypes.c_void_p,wt.HANDLE,wt.DWORD,wt.DWORD,wt.DWORD,ctypes.c_size_t)
    unmap=api('UnmapViewOfFile',wt.BOOL,ctypes.c_void_p)
    close=api('CloseHandle',wt.BOOL,wt.HANDLE)
    ticks=api('GetTickCount64',ctypes.c_uint64)
    h=openmap(6,False,name)
    if not h:return 'closed'
    ptr=None
    try:
        ptr=mapview(h,6,0,0,16)
        if not ptr:return 'closed'
        words=(ctypes.c_uint32*4).from_address(ptr)
        if words[0]!=MAGIC or ((ticks()-words[1])&0xffffffff)>1500:return 'inactive'
        packet=((1+secrets.randbelow(0x7ffffe))<<8)|labels.index(label)
        if packet==words[3]:packet^=256
        words[2]=packet
        deadline=time.monotonic()+1.1
        while time.monotonic()<deadline:
            if words[3]==packet:return 'ack'
            if words[0]!=MAGIC:break
            time.sleep(.035)
        return 'unconfirmed'
    finally:
        if ptr:unmap(ptr)
        close(h)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('cue',choices=LABELS)
    status=send(p.parse_args().cue)
    print(status)
    raise SystemExit(0 if status=='ack' else 2)
