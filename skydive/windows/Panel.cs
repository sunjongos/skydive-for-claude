using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Timer=System.Windows.Forms.Timer;

static class Intent {
    public static string Parse(string words) {
        string s=Finder.Key(words);
        if(Regex.IsMatch(s,@"(멈춰|중지|그만|정지|종료|중단|마이크꺼)"))return ":stop";
        if(s=="아니"||s=="아니야"||s=="전체"||s=="목록"||s=="모두")return ":clear";
        if(s=="다시"||s=="다시읽기")return ":scan";
        if(s=="다음"||s=="다음항목"||s=="아래로")return ":next";
        if(s=="이전"||s=="위로")return ":back";
        if(s=="위치표시"||s=="위치"||s=="표시"||s=="보여줘")return ":here";
        string[] nos={"첫번째","두번째","세번째","네번째","다섯번째"};
        int i=Array.IndexOf(nos,s); if(i>=0)return ":"+(i+1);
        return Regex.Replace(s,@"(버튼|메뉴|탭|입력란)?(을|를|이|가)?(어디야|찾아줘|보여줘|위치알려줘|어딨어|표시해줘|눌러줘|찾아)$","");
    }
    public static bool SameOrder(List<Item> a,List<Item> b) {
        return a.Count==b.Count&&a.Zip(b,(x,y)=>Finder.Same(x,y)&&x.WindowTitle==y.WindowTitle).All(x=>x);
    }
    public static bool CanAct(Item item){return item!=null&&item.El!=null&&item.Id!=null&&item.Verb!="표시";}
}
sealed class RegionPicker:Form {
    Point start; bool drag;
    public Rectangle Selection;
    public RegionPicker(Rectangle area) {
        StartPosition=FormStartPosition.Manual;FormBorderStyle=FormBorderStyle.None;ShowInTaskbar=false;
        Bounds=area;TopMost=true;Cursor=Cursors.Cross;Opacity=.32;BackColor=Color.Black;DoubleBuffered=true;
        KeyPreview=true;
        KeyDown+=(s,e)=>{if(e.KeyCode==Keys.Escape)DialogResult=DialogResult.Cancel;};
        MouseDown+=(s,e)=>{if(e.Button!=MouseButtons.Left){DialogResult=DialogResult.Cancel;return;}start=e.Location;drag=true;Capture=true;};
        MouseMove+=(s,e)=>{if(drag){
            Selection=Rectangle.Intersect(ClientRectangle,Rectangle.FromLTRB(Math.Min(e.X,start.X),Math.Min(e.Y,start.Y),Math.Max(e.X,start.X),Math.Max(e.Y,start.Y)));
            Invalidate();}};
        MouseUp+=(s,e)=>{if(!drag)return;drag=false;Capture=false;
            Selection=RectangleToScreen(Selection);
            DialogResult=Selection.Width>14&&Selection.Height>10?DialogResult.OK:DialogResult.Cancel;};
    }
    protected override void OnPaint(PaintEventArgs e) {
        e.Graphics.DrawString("읽을 부분을 드래그하세요    ·    Esc 취소",SystemFonts.CaptionFont,Brushes.White,12,10);
        if(drag)e.Graphics.FillRectangle(Brushes.Aquamarine,Selection);
    }
}
sealed class Pilot:Form {
    [DllImport("user32.dll")]static extern bool GetWindowRect(IntPtr h,out Rect r);
    [StructLayout(LayoutKind.Sequential)]struct Rect {public int l,t,r,b;}
    [DllImport("user32.dll")]static extern bool IsIconic(IntPtr h);
    static readonly Color bg=Color.FromArgb(17,23,43),mint=Color.FromArgb(81,234,196),
        muted=Color.FromArgb(182,193,221),purple=Color.FromArgb(94,77,223),slate=Color.FromArgb(44,56,88),red=Color.FromArgb(155,46,70);
    TextBox query=new TextBox();
    ListBox choices=new ListBox();
    Label help,app,info,spoken,level;
    Panel intro;
    Button show,run,refresh,watch,voice,ocr,stop;
    Timer clock=new Timer{Interval=1400};
    IntPtr target;
    uint pid;
    int epoch,scanId;
    bool hot,panic,acting,tracking,scanning,reading,fromVoice,autoFilter;
    int micBusy;
    Ring ring;
    RegionPicker picker;
    CancellationTokenSource mic;
    List<Item> items=new List<Item>();
    string appName="";
    Form lab;
    Label LabelAt(string s,int x,int y,int w,int h,int size,Color c) {
        var v=new Label{Text=s,Location=new Point(x,y),Size=new Size(w,h),ForeColor=c,
           Font=new Font("맑은 고딕",size,FontStyle.Bold),UseMnemonic=false,AutoEllipsis=true};
        Controls.Add(v);return v;
    }
    Button Btn(string text,int x,int y,int w,Color c,Action act){
        var v=new Button{Text=text,Location=new Point(x,y),Size=new Size(w,39),FlatStyle=FlatStyle.Flat,
            BackColor=c,ForeColor=c==mint?bg:Color.White,Cursor=Cursors.Hand,UseMnemonic=false};
        v.FlatAppearance.BorderSize=0;v.Click+=(s,e)=>act();Controls.Add(v);return v;
    }
    public Pilot(){
        Text="Skydive 3.0   ·   Windows";BackColor=bg;ForeColor=Color.White;
        Font=new Font("맑은 고딕",10);AutoScaleMode=AutoScaleMode.Dpi;AutoScaleDimensions=new SizeF(96,96);
        ClientSize=new Size(528,626);FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;KeyPreview=true;
        StartPosition=FormStartPosition.CenterScreen;
        LabelAt("SKYDIVE   3.1   비진료용",21,15,288,32,13,mint);
        Btn("연습 창",313,12,87,slate,OpenLab);
        stop=Btn("모두 정지",409,12,98,red,Stop);
        help=LabelAt("대상 앱에서 Ctrl + Alt + Space를 누르세요.",21,61,486,27,11,Color.White);
        app=LabelAt("먼저 연습 창에서 저장 버튼을 찾아보세요.",21,91,486,24,9,muted);
        query.SetBounds(22,124,484,34);query.Font=new Font("맑은 고딕",13);
        query.AccessibleName="버튼 이름 · 한글 초성 · 검색";Controls.Add(query);
        voice=Btn("마이크 켜기",22,171,142,purple,Microphone);
        watch=Btn("변경 감지 켜기",174,171,159,slate,ToggleWatch);
        ocr=Btn("화면 글자 읽기",343,171,163,slate,ReadArea);
        spoken=LabelAt("오프라인 음성   ·   저장, 다음, 두 번째, 멈춰",22,222,414,27,9,muted);
        level=LabelAt("",438,221,70,24,10,mint);
        choices.SetBounds(22,254,484,218);choices.BackColor=Color.FromArgb(32,43,71);
        choices.ForeColor=Color.White; choices.BorderStyle=BorderStyle.None;
        choices.IntegralHeight=false;choices.HorizontalScrollbar=true;choices.AccessibleName="선택 창 항목";
        choices.Font=new Font("맑은 고딕",11);Controls.Add(choices);
        intro=new Panel{Bounds=choices.Bounds,BackColor=choices.BackColor};
        Controls.Add(intro);intro.BringToFront();
        string[] introTitle={"01   창 선택","02   항목 찾기","03   위치 확인"};
        string[] introNote={"연습 창을 열거나 다른 창에서 Ctrl + Alt + Space","저장, ㅈㅈ을 입력하거나 마이크를 켜고 “저장”","Enter로 위치를 표시하고 조작할 때만 따로 승인"};
        for(int j=0;j<3;j++){
            intro.Controls.Add(new Label{Left=19,Top=14+j*66,Width=440,Height=25,Text=introTitle[j],ForeColor=mint,Font=new Font("맑은 고딕",10,FontStyle.Bold)});
            intro.Controls.Add(new Label{Left=19,Top=40+j*66,Width=451,Height=24,Text=introNote[j],ForeColor=Color.White});
        }
        show=Btn("위치 표시   ↵",22,487,146,mint,()=>Do(false));
        refresh=Btn("다시 읽기",178,487,137,slate,()=>Scan(target,false));
        run=Btn("선택 항목",325,487,181,purple,()=>Do(true));
        info=LabelAt("음성은 찾기와 표시에만 사용합니다.",22,539,484,46,9,Color.White);
        var footer=LabelAt("Ctrl + Alt + End   모두 정지      /      Esc   패널에서 정지",22,588,485,28,9,muted);
        query.TextChanged+=(s,e)=>{if(!autoFilter)Filter(null);};
        choices.SelectedIndexChanged+=(s,e)=>{ClearRing();Buttons();};
        choices.DoubleClick+=(s,e)=>Do(false);
        KeyDown+=(s,e)=>{
            if(e.KeyCode==Keys.Escape){e.SuppressKeyPress=true;Stop();}
            if(e.KeyCode==Keys.Enter&&(query.Focused||choices.Focused)){
                e.SuppressKeyPress=true;
                if(Intent.Parse(query.Text)==":stop")Stop();else Do(false);
            }
            if(query.Focused&&e.KeyCode==Keys.Down&&choices.Items.Count>0){e.SuppressKeyPress=true;choices.Focus();}
        };
        clock.Tick+=(s,e)=>{
            if(!tracking||acting||scanning||reading||target==IntPtr.Zero)return;
            IntPtr current=Native.GetForegroundWindow();
            if(current!=target&&current!=Handle)return;
            if(!Scope.Allows(target,pid)){Stop();return;}
            if(!IsIconic(target))Scan(target,true);
        };
        Shown+=(s,e)=>{
            hot=Native.RegisterHotKey(Handle,17,0x4003,0x20);
            panic=Native.RegisterHotKey(Handle,18,0x4003,0x23);
            if(!hot){
                help.Text="다른 앱을 읽으려면 ‘3초 후 읽기’를 누르세요.";
                intro.Controls[1].Text="연습 창을 열거나 ‘3초 후 읽기’를 누르고 앱으로 전환";
            }
            if(!panic)footer.Text="정지 단축키 등록 안 됨   /   패널에서 Esc 또는 모두 정지";
            if(!Voice.Ready)spoken.Text="음성팩 없음 · 검색칸에서 Win + H로 받아쓰기";
            Buttons();
        };
        Resize+=(s,e)=>{if(WindowState==FormWindowState.Minimized&&mic!=null)Silence();};
        FormClosing+=(s,e)=>{Stop();if(lab!=null&&!lab.IsDisposed)lab.Close();};
        FormClosed+=(s,e)=>{if(hot)Native.UnregisterHotKey(Handle,17);if(panic)Native.UnregisterHotKey(Handle,18);clock.Dispose();};
        Buttons();
    }
    void OpenLab(){
        if(lab==null||lab.IsDisposed) {
            lab=new Form{Text="Skydive  ·  연습 창",StartPosition=FormStartPosition.CenterScreen,
                Size=new Size(460,260),Font=new Font("맑은 고딕",11)};
            var label=new Label{Text="연습 전용입니다. 실제 파일은 저장하지 않습니다.",Left=16,Top=18,Width=417,Height=48};
            lab.Controls.Add(label);
            var save=new Button{Text="저장",Left=16,Top=72,Width=124,Height=44};
            var toggle=new CheckBox{Text="상세 보기",Left=165,Top=74,Width=150,Height=38};
            var extra=new Button{Text="다른 이름으로 저장",Left=16,Top=135,Width=220,Height=42,Visible=false};
            lab.Controls.Add(save);lab.Controls.Add(toggle);lab.Controls.Add(extra);
            save.Click+=(s,e)=>{label.Text="저장 버튼을 눌렀습니다. 연습 완료!";};
            extra.Click+=(s,e)=>{label.Text="추가 항목을 찾았습니다. 연습 완료!";};
            toggle.CheckedChanged+=(s,e)=>extra.Visible=toggle.Checked;
        }
        var space=Screen.FromControl(this).WorkingArea;
        if(space.Width>=Width+lab.Width+32){
            Left=space.Left+(space.Width-Width-lab.Width-18)/2;
            lab.StartPosition=FormStartPosition.Manual;lab.Left=Right+18;lab.Top=Top;
        }
        lab.Show();Scope.Lab=lab.Handle;lab.Activate();Scan(lab.Handle,false);
    }
    protected override void WndProc(ref Message msg) {
        if(msg.Msg==0x312){
            if(msg.WParam.ToInt32()==18)Stop();
            if(msg.WParam.ToInt32()==17&&!acting&&!reading)Scan(Native.GetForegroundWindow(),false);
        }
        base.WndProc(ref msg);
    }
    void ClearRing(){if(ring!=null&&!ring.IsDisposed)ring.Close();ring=null;}
    void SetWatch(bool on){
        tracking=on;clock.Enabled=on;watch.Text=on?"변경 감지 중":"변경 감지 켜기";watch.BackColor=on?purple:slate;
    }
    void ToggleWatch(){SetWatch(!tracking);if(tracking)Scan(target,true);}
    void Stop(){
        ++epoch;++scanId;scanning=false;SetWatch(false);Silence();ClearRing();
        if(picker!=null&&!picker.IsDisposed)picker.DialogResult=DialogResult.Cancel;
        target=IntPtr.Zero;pid=0;items.Clear();query.Clear();choices.Items.Clear();
        app.Text=hot?"대상 해제 · Ctrl + Alt + Space로 창 선택":"대상 해제 · 3초 후 읽기로 창 선택";
        info.Text=acting?"후속 동작 중단 · 이미 전달된 동작은 대상 앱에서 확인하세요.":"정지했습니다. 창 연결, 마이크와 변경 감지를 해제했습니다.";
        Buttons();
    }
    void Buttons(){
        var x=choices.SelectedItem as Item;
        bool ready=!acting&&!reading;
        choices.Visible=target!=IntPtr.Zero;intro.Visible=target==IntPtr.Zero;
        query.Enabled=target!=IntPtr.Zero&&ready;
        show.Enabled=ready&&x!=null;run.Enabled=ready&&Intent.CanAct(x);
        run.Text=x==null?"조작 확인…":!Intent.CanAct(x)?"표시 전용":x.Verb+" 확인…";
        watch.Enabled=ocr.Enabled=ready&&target!=IntPtr.Zero;
        voice.Enabled=Voice.Ready&&((target!=IntPtr.Zero&&ready&&micBusy==0)||mic!=null);
        refresh.Enabled=ready&&!scanning;refresh.Text=target==IntPtr.Zero?"3초 후 읽기":"다시 읽기";
        foreach(var btn in new[]{voice,watch,ocr,show,run,refresh}){
            if(!btn.Enabled)btn.BackColor=Color.FromArgb(145,157,181);
            else if(btn==voice)btn.BackColor=mic==null?purple:red;
            else if(btn==watch)btn.BackColor=tracking?purple:slate;
            else btn.BackColor=btn==show?mint:btn==run?purple:slate;
        }
    }
    void Filter(Item prior){
        ClearRing();choices.BeginUpdate();choices.Items.Clear();
        foreach(var x in items.Select(v=>new {v,score=Finder.Score(v,query.Text)}).Where(o=>o.score>0).OrderByDescending(o=>o.score))
            choices.Items.Add(x.v);
        int index=-1;
        if(prior!=null&&prior.Id!=null)
            for(int i=0;i<choices.Items.Count;i++)if(Finder.Same(prior,(Item)choices.Items[i])){index=i;break;}
        if(choices.Items.Count>0)choices.SelectedIndex=index>=0?index:0;
        choices.EndUpdate();Buttons();
        info.Text=choices.Items.Count+"개 일치   ·   Enter로 표시   ·   조작은 오른쪽 확인 버튼";
    }
    async void Scan(IntPtr h,bool silent){
        if(acting||reading||(silent&&scanning))return;
        int ticket=++scanId;scanning=true;Buttons();
        try{
            if(h==IntPtr.Zero){
                info.Text="3초 안에 대상 앱으로 전환하세요.";await Task.Delay(3000);
                if(ticket!=scanId||IsDisposed)return;h=Native.GetForegroundWindow();
            }
            uint owner=Native.Owner(h);
            if(!Scope.Allows(h,owner)){
                Stop();info.Text="제한된 창입니다. 비진료용 Office, 메모장 또는 연습 창만 사용하세요.";return;
            }
            if(!silent&&(h!=target||owner!=pid)){
                ++epoch;Silence();SetWatch(false);items.Clear();query.Clear();choices.Items.Clear();
                target=h;pid=owner;ClearRing();Buttons();
            }
            if(h!=target||pid!=owner)return;
            if(!silent)info.Text="창의 접근성 항목을 읽는 중…";
            var process=Process.GetProcessById((int)owner);
            using(process){appName=process.ProcessName;}
            var task=Task.Run(()=>Finder.Scan(h,owner));
            if(await Task.WhenAny(task,Task.Delay(7500))!=task)throw new TimeoutException();
            var result=await task;
            if(ticket!=scanId||IsDisposed||h!=target)return;
            if(!Scope.Allows(h,owner)){Stop();return;}
            string verifiedTitle=Native.Title(h);
            if(result.Any(x=>x.WindowTitle!=verifiedTitle)){Stop();return;}
            bool changed=!Intent.SameOrder(items,result);
            if(changed||!silent) {
                var prior=choices.SelectedItem as Item;items=result;Filter(prior);
                if(silent)info.Text="화면 변경 감지 · "+items.Count+"개 항목을 다시 읽었습니다.";
                app.Text=appName+"    /    "+items.Count+"개"+(items.Count==300?" (최대)":"")+"    /    "+DateTime.Now.ToString("HH:mm:ss");
            }
            if(!silent){WindowState=FormWindowState.Normal;Show();Activate();query.Focus();}
            if(result.Count==0)info.Text="접근성 항목이 없습니다. ‘화면 글자 읽기’로 영역을 선택하세요.";
        } catch(Exception){
            if(ticket==scanId&&!IsDisposed){SetWatch(false);items.Clear();choices.Items.Clear();info.Text="읽기 실패 · 다시 창을 지정하세요.";}
        } finally {if(ticket==scanId&&!IsDisposed){scanning=false;Buttons();}}
    }
    void Silence(){
        var old=mic;mic=null;if(old!=null){old.Cancel();TopMost=false;}
        voice.Text="마이크 켜기";voice.BackColor=purple;level.Text="";
        spoken.Text=Voice.Ready?"마이크 꺼짐   ·   저장, 다음, 두 번째, 멈춰":"음성팩 없음 · 검색칸에서 Win + H";
    }
    async void Microphone(){
        if(mic!=null){Silence();Buttons();return;}
        if(!Voice.Ready||target==IntPtr.Zero||acting||reading||micBusy!=0)return;
        var src=new CancellationTokenSource();mic=src;micBusy=1;TopMost=true;
        voice.Text="마이크 끄기";voice.BackColor=red;spoken.Text="한국어 모델 준비 중…";
        var feedback=new Progress<Tuple<string,bool,float>>(v=>{
            if(IsDisposed||src!=mic)return;
            level.Text=new String('▮',Math.Min(6,(int)(v.Item3*18)));
            if(v.Item1.Length==0)return;
            spoken.Text=(v.Item2?"인식   ":"듣는 중   ")+v.Item1;
            if(v.Item2&&Intent.Parse(v.Item1)==":stop"){Stop();return;}
            if(v.Item2&&!acting&&!reading)Dispatch(v.Item1);
        }) as IProgress<Tuple<string,bool,float>>;
        string message="마이크를 종료했습니다. 최대 90초 동안만 듣습니다.";
        try{
            await Task.Run(()=>{
                using(var engine=new Voice()){
                    if(src.IsCancellationRequested)return;
                    feedback.Report(Tuple.Create("명령을 말씀하세요",false,0f));
                    Mic.Listen(90,()=>src.IsCancellationRequested,(s,n,x)=>{
                        bool final;var word=engine.Feed(s,n,out final);
                        if(!src.IsCancellationRequested)feedback.Report(Tuple.Create(word,final,x));
                    });
                }
            });
        }catch(Exception){message="음성 시작 실패 · 모델 폴더와 Windows 마이크 권한을 확인하세요.";}
        finally{micBusy=0;if(!IsDisposed){if(mic==src){Silence();spoken.Text=message;}Buttons();}src.Dispose();}
    }
    void Dispatch(string words){
        string k=Intent.Parse(words);
        if(k==":stop"){Stop();return;}
        if(k==":scan"){Scan(target,true);return;}
        if(k==":clear"){query.Clear();return;}
        if(k=="")return;
        if(k[0]!=':'){
            autoFilter=true;query.Text=k;autoFilter=false;Filter(null);
            if(choices.Items.Count!=1){info.Text="후보 "+choices.Items.Count+"개 · 목록에서 선택하세요.";return;}
        } else if(choices.Items.Count>0){
            int i=choices.SelectedIndex;
            if(k==":next")i++;
            else if(k==":back")i--;
            else if(k!=":here")i=Int32.Parse(k.Substring(1))-1;
            if(i<0||i>=choices.Items.Count)return;
            choices.SelectedIndex=i;
        }
        if(choices.SelectedItem!=null){fromVoice=true;Do(false);fromVoice=false;}
    }
    bool SameTarget(IntPtr h,uint owner) {
        return h!=IntPtr.Zero&&h==target&&owner==pid&&Scope.Allows(h,owner)&&!IsIconic(h);
    }
    async void ReadArea(){
        if(acting||reading||target==IntPtr.Zero)return;
        var h=target;uint owner=pid;int token=++epoch;
        ++scanId;scanning=false;reading=true;Silence();SetWatch(false);ClearRing();Buttons();
        try{
            if(!SameTarget(h,owner)||!Native.SetForegroundWindow(h))throw new InvalidOperationException();
            await Task.Delay(180);
            if(token!=epoch||IsDisposed)return;
            Rect rect;
            if(Native.GetForegroundWindow()!=h||!GetWindowRect(h,out rect))throw new InvalidOperationException();
            var title=Native.Title(h);
            var area=Rectangle.Intersect(Rectangle.FromLTRB(rect.l,rect.t,rect.r,rect.b),SystemInformation.VirtualScreen);
            Rectangle selected;
            using(picker=new RegionPicker(area)){
                if(picker.ShowDialog()!=DialogResult.OK)return;
                selected=picker.Selection;
            }
            if(token!=epoch||IsDisposed)return;
            if(!SameTarget(h,owner))return;
            Native.SetForegroundWindow(h);await Task.Delay(200);
            if(token!=epoch||IsDisposed||Native.GetForegroundWindow()!=h||!SameTarget(h,owner)||Native.Title(h)!=title)return;
            if(selected.Width>4096||selected.Height>4096)throw new InvalidOperationException();
            List<Item> found;
            using(var image=new Bitmap(selected.Width,selected.Height)){
                using(var g=Graphics.FromImage(image))g.CopyFromScreen(selected.Location,Point.Empty,selected.Size);
                found=await Task.Run(()=>LocalText.Lines(image,selected.Location));
            }
            if(token!=epoch||IsDisposed||!SameTarget(h,owner)||Native.Title(h)!=title)return;
            foreach(var x in found)x.WindowTitle=title;
            items=found;query.Clear();Filter(null);
            app.Text=appName+"    /    문자 "+found.Count+"줄    /    위치 표시 전용";
            info.Text="읽은 순간의 위치입니다. 화면이 바뀌면 다시 읽으세요.";
        }catch(Exception){if(token==epoch&&!IsDisposed)info.Text="영역을 읽지 못했습니다. 창과 언어 팩을 확인하세요.";}
        finally{picker=null;reading=false;if(!IsDisposed){Buttons();if(token==epoch)Activate();}}
    }
    async void Do(bool act){
        var x=choices.SelectedItem as Item;
        if(x==null||acting||reading||(act&&!Intent.CanAct(x)))return;
        bool audio=fromVoice;var h=target;var owner=pid;int token=++epoch;
        if(audio&&Native.GetForegroundWindow()!=h&&Native.GetForegroundWindow()!=Handle)return;
        ++scanId;scanning=false;acting=true;ClearRing();Buttons();
        try{
            if(!SameTarget(h,owner)||x.WindowTitle!=Native.Title(h))throw new InvalidOperationException();
            if(act){
                Silence();
                if(MessageBox.Show(this,appName+"\n"+x.WindowTitle+"\n"+x.Role+"  ·  "+x.Name+"\n\n"+x.Verb+
                   " 동작을 한 번 요청할까요?\n전송·삭제 등은 되돌릴 수 없습니다.","Skydive 3",MessageBoxButtons.YesNo,
                   MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
            }
            if(token!=epoch||IsDisposed)return;
            if(x.El!=null)await Task.Run(()=>Finder.Check(x,h,owner));
            if(token!=epoch||IsDisposed||!SameTarget(h,owner))return;
            if(!audio&&!Native.SetForegroundWindow(h))throw new InvalidOperationException();
            await Task.Delay(125);
            if(token!=epoch||IsDisposed||!SameTarget(h,owner))return;
            if(act){
                items.Clear();choices.Items.Clear();info.Text="동작 요청 중…";
                string answer=await Task.Run(()=>Finder.Run(x,h,owner,()=>System.Threading.Volatile.Read(ref epoch)!=token));
                if(epoch==token&&!IsDisposed)info.Text=answer;
            }else{
                if(x.El!=null)await Task.Run(()=>Finder.Check(x,h,owner));
                if(epoch!=token||IsDisposed||!SameTarget(h,owner)||x.WindowTitle!=Native.Title(h))return;
                IntPtr front=Native.GetForegroundWindow();
                if(front!=h&&(!audio||front!=Handle))return;
                if(front==Handle&&Bounds.IntersectsWith(x.Area)){
                    info.Text="패널에 가려져 있습니다. 패널을 옮기거나 위치 표시를 누르세요.";return;
                }
                ring=new Ring(x.Area);ring.Show();info.Text="위치를 표시했습니다. 동작은 실행하지 않았습니다.";
            }
        }catch(Exception){if(epoch==token&&!IsDisposed)info.Text="창 변경 또는 응답 없음 · 대상 앱에서 결과를 확인하세요.";}
        finally{acting=false;if(!IsDisposed)Buttons();}
    }
    [STAThread]static void Main(string[] args){
        if(args.Length==1&&args[0]=="--test"){Tests.Run();return;}
        Native.SetProcessDPIAware();Application.EnableVisualStyles();
        if(MessageBox.Show("진료 중에는 이 패널을 사용하지 마세요.\n\nEMR·OCS와 환자 정보가 없는 별도 업무용 PC에서만 사용하세요.\n전역 단축키가 등록되며 화면 읽기와 음성 기능을 사용할 수 있습니다.\n\n비진료용 PC에서 시작하시겠습니까?",
            "Skydive 3.1 · 비진료 전용",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
        if(args.Length==1&&args[0]=="--fixture"){Tests.Fixture();return;}
        Application.Run(new Pilot());
    }
}
