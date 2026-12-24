using System;
using System.IO;
using System.Text;
using System.Runtime.Serialization;
using System.Runtime.Serialization.Json;
using System.Runtime.InteropServices;
using System.Threading;

sealed class Voice : IDisposable {
    const string dll="libvosk.dll";
    const CallingConvention C=CallingConvention.Cdecl;
    [DllImport(dll,CallingConvention=C)]static extern void vosk_set_log_level(int n);
    [DllImport(dll,CallingConvention=C)]static extern IntPtr vosk_model_new(byte[] path);
    [DllImport(dll,CallingConvention=C)]static extern void vosk_model_free(IntPtr handle);
    [DllImport(dll,CallingConvention=C)]static extern IntPtr vosk_recognizer_new_grm(IntPtr model,float rate,byte[] grammar);
    [DllImport(dll,CallingConvention=C)]static extern void vosk_recognizer_free(IntPtr handle);
    [DllImport(dll,CallingConvention=C)]static extern int vosk_recognizer_accept_waveform_s(IntPtr r,short[] data,int length);
    [DllImport(dll,CallingConvention=C)]static extern IntPtr vosk_recognizer_result(IntPtr r);
    [DllImport(dll,CallingConvention=C)]static extern IntPtr vosk_recognizer_partial_result(IntPtr r);
    [DllImport(dll,CallingConvention=C)]static extern IntPtr vosk_recognizer_final_result(IntPtr r);
    [DataContract]class Words{
        [DataMember(Name="text")]public string Text{get;set;}
        [DataMember(Name="partial")]public string Partial{get;set;}
    }
    public const string Folder="vosk-model-small-ko-0.22";
    IntPtr model,rec;
    public static bool Ready {
        get {string p=AppDomain.CurrentDomain.BaseDirectory;return File.Exists(Path.Combine(p,"libvosk.dll"))&&File.Exists(Path.Combine(p,Folder,"am","final.mdl"));}
    }
    public Voice(bool stopOnly=false,bool viewer=false){
        segment=viewer;
        if(!Ready)throw new FileNotFoundException("voice");
        vosk_set_log_level(-1);
        model=vosk_model_new(Encoding.UTF8.GetBytes(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,Folder)+"\0"));
        if(model==IntPtr.Zero)throw new InvalidOperationException("model");
        var phrases="저장|저장|저장|저장|저장 버튼 찾아 줘|버튼|다음|이전|이전|이전|두번째|첫번째|첫번째|첫번째|세번째|네번째|다섯번째|취소|중지|멈춰|검색|다시 읽기|이름으로 저장|그만|정지|확인|종료|위치 표시|다시|메뉴|파일|열기|설정|복사|붙여넣기|시작|인쇄|새로고침|새 문서|닫기|전체|모두|도움말|편집|보기|위로|아래로|로그인|선택|추가|필터|조회|다음 페이지|처음|지우기|찾기|다음 항목|새 탭|뒤로|앞으로|일시 정지|중단|마이크 꺼|정지 해|위치|목록|보여 줘|실행|삭제|보내기|새로 고침|오른쪽|왼쪽|해 줘|다운로드|다른 이름으로 저장|아니|아니야".Split('|');
        if(stopOnly)phrases="멈춰|지금 멈춰 줘|잠깐 멈춰|그만|그만해|중지|작업 중지|작업 중단|중단|정지|스톱|잠깐|취소|다음|확인|계속|시작|안녕하세요|고마워".Split('|');
        if(viewer)phrases="다음|다음 사진|이전|이전 사진|확대|축소|크게|작게|원래 크기|화면 맞춤|전체 보기|위로|아래로|맨 위로|맨 아래로|처음으로|끝 으로|왼쪽|오른쪽|멈춰|정지|중단|중지|잠깐|잠깐|취소|그만|스톱|아니|아니야|안녕하세요|고마워|확인|하지 마|말고|지금|보내기|취소|한번|다시|삭제|진료|다음 으로|하지 마|내리지 마|올리지 마|안돼".Split('|');
        var grammar="[\""+String.Join("\",\"",phrases)+"\"]";
        rec=vosk_recognizer_new_grm(model,16000f,Encoding.UTF8.GetBytes(grammar+"\0"));
        if(rec==IntPtr.Zero){Dispose();throw new InvalidOperationException("recognizer");}
    }
    string Read(IntPtr p) {
        if(p==IntPtr.Zero)return "";
        int size=0;while(size<100000&&Marshal.ReadByte(p,size)!=0)size++;
        byte[] bytes=new byte[size];Marshal.Copy(p,bytes,0,size);
        using(var ms=new MemoryStream(bytes)){
            var r=(Words)new DataContractJsonSerializer(typeof(Words)).ReadObject(ms);
            return (r.Text??r.Partial??"").Trim();
        }
    }
    // Only the viewer segments short utterances. 11200 samples at 16 kHz
    // correspond to 700 ms. Other modes keep their original endpointing.
    readonly bool segment;
    int silence;
    bool active;
    public string Feed(short[] s,int n,out bool final) {
        bool flush=false;
        if(segment){
            long total=0;
            for(int i=0;i<n;i++)total+=Math.Abs((int)s[i]);
            if(total>n*180){active=true;silence=0;}
            else if(active){silence+=n;flush=silence>=11200;}
        }
        int status=vosk_recognizer_accept_waveform_s(rec,s,n);
        if(status<0)throw new InvalidOperationException("recognition");
        final=status==1||flush;
        if(final){active=false;silence=0;}
        if(flush&&status==0)return End();
        return Read(final?vosk_recognizer_result(rec):vosk_recognizer_partial_result(rec));
    }
    public string End(){return Read(vosk_recognizer_final_result(rec));}
    public void Dispose(){
        if(rec!=IntPtr.Zero){vosk_recognizer_free(rec);rec=IntPtr.Zero;}
        if(model!=IntPtr.Zero){vosk_model_free(model);model=IntPtr.Zero;}
    }
}

