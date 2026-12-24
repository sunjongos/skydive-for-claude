using System;
using System.Runtime.InteropServices;
using System.Threading;
using System.Diagnostics;

static class Mic {
    [StructLayout(LayoutKind.Sequential,Pack=2)]
    struct Format {public ushort type,channels; public uint rate,bytes;public ushort align,bits,extra;}
    [StructLayout(LayoutKind.Sequential)]
    struct Header {public IntPtr data;public uint length,recorded; public IntPtr user;public uint flags,loops;public IntPtr next,reserved;}
    [DllImport("winmm.dll")]static extern uint waveInOpen(out IntPtr h,uint id,ref Format f,IntPtr cb,IntPtr instance,uint flags);
    [DllImport("winmm.dll")]static extern uint waveInPrepareHeader(IntPtr h,IntPtr b,int n);
    [DllImport("winmm.dll")]static extern uint waveInAddBuffer(IntPtr h,IntPtr b,int n);
    [DllImport("winmm.dll")]static extern uint waveInStart(IntPtr h);
    [DllImport("winmm.dll")]static extern uint waveInReset(IntPtr h);
    [DllImport("winmm.dll")]static extern uint waveInUnprepareHeader(IntPtr h,IntPtr b,int n);
    [DllImport("winmm.dll")]static extern uint waveInClose(IntPtr h);
    static void Check(uint result) { if(result!=0)throw new InvalidOperationException("waveIn "+result); }
    public static void Listen(int seconds,Func<bool> stop,Action<short[],int,float> consume) {
        var f=new Format{type=1,channels=1,rate=16000,bytes=32000,align=2,bits=16};
        IntPtr mic;
        Check(waveInOpen(out mic,0xffffffff,ref f,IntPtr.Zero,IntPtr.Zero,0));
        var blocks=new IntPtr[12];var audio=new IntPtr[12];int n=Marshal.SizeOf(typeof(Header));
        var samples=new short[1600];
        try {
            for(int j=0;j<blocks.Length;j++){
                audio[j]=Marshal.AllocHGlobal(3200);blocks[j]=Marshal.AllocHGlobal(n);
                Marshal.StructureToPtr(new Header{data=audio[j],length=3200},blocks[j],false);
                Check(waveInPrepareHeader(mic,blocks[j],n));Check(waveInAddBuffer(mic,blocks[j],n));
            }
            if(stop())return;
            Check(waveInStart(mic));
            var watch=Stopwatch.StartNew();int p=0;
            while(!stop()&&watch.Elapsed.TotalSeconds<seconds) {
                var head=(Header)Marshal.PtrToStructure(blocks[p],typeof(Header));
                if((head.flags&1)==0){Thread.Sleep(8);continue;}
                int count=Math.Min((int)head.recorded/2,samples.Length);
                Marshal.Copy(audio[p],samples,0,count);
                int peak=0;for(int i=0;i<count;i++)peak=Math.Max(peak,Math.Abs((int)samples[i]));
                Check(waveInAddBuffer(mic,blocks[p],n));p=(p+1)%blocks.Length;
                if(!stop()&&count>0)consume(samples,count,peak/32768f);
                Array.Clear(samples,0,samples.Length);
            }
        } finally {
            waveInReset(mic);Array.Clear(samples,0,samples.Length);
            for(int j=0;j<blocks.Length;j++){
                if(blocks[j]!=IntPtr.Zero) {
                    waveInUnprepareHeader(mic,blocks[j],n);
                    Marshal.FreeHGlobal(blocks[j]);
                }
                if(audio[j]!=IntPtr.Zero){Marshal.Copy(samples,0,audio[j],samples.Length);Marshal.FreeHGlobal(audio[j]);}
            }
            waveInClose(mic);
        }
    }
}
