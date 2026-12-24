// Skydive 3 · Windows companion, .NET Framework 4.8, x64.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Automation;
using System.Windows.Forms;
using CT = System.Windows.Automation.ControlType;
using Button = System.Windows.Forms.Button;
using Timer = System.Windows.Forms.Timer;

static class Native {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool RegisterHotKey(IntPtr h,int id,uint mod,uint vk);
    [DllImport("user32.dll")] public static extern bool UnregisterHotKey(IntPtr h,int id);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h,StringBuilder s,int size);
    public static string Title(IntPtr h){ var s=new StringBuilder(1024);GetWindowText(h,s,s.Capacity);return s.ToString(); }
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
    public static uint Owner(IntPtr h) { uint pid; GetWindowThreadProcessId(h,out pid); return pid; }
}

sealed class Item {
    public AutomationElement El;
    public int[] Id;
    public string Name, Role, Verb, WindowTitle;
    public Rectangle Area;
    public override string ToString() {return Role+"    "+Name;}
}

static class Scope {
    public static IntPtr Lab;
    static readonly Regex Sensitive=new Regex("EMR|OCS|EHR|PACS|의무기록|환자|진료|차트|처방|원무|의료정보|병동|검사결과",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    public static bool SafeTitle(string s){
        return !string.IsNullOrWhiteSpace(s)&&s.Length<1023&&!Sensitive.IsMatch(Regex.Replace(s.Normalize(NormalizationForm.FormKC),@"[\W_]+",""));
    }
    public static bool Approved(string path){
        if(string.IsNullOrEmpty(path))return false;
        var key=path.ToLowerInvariant();
        if(key==System.IO.Path.Combine(Environment.SystemDirectory,"notepad.exe").ToLowerInvariant())return true;
        foreach(var dir in new[]{Environment.SpecialFolder.ProgramFiles,Environment.SpecialFolder.ProgramFilesX86}){
            string root=Environment.GetFolderPath(dir);
            if(string.IsNullOrEmpty(root))continue;
            foreach(var file in new[]{"excel.exe","winword.exe","powerpnt.exe"})
                if(key==System.IO.Path.Combine(root,@"Microsoft Office\root\Office16",file).ToLowerInvariant())return true;
        }
        return false;
    }
    public static bool Allows(IntPtr h,uint pid){
        try{
            if(h==IntPtr.Zero||pid==0||Native.Owner(h)!=pid)return false;
            using(var p=Process.GetProcessById((int)pid)){
                if(pid==Process.GetCurrentProcess().Id)return h==Lab;
                if(!Approved(p.MainModule.FileName))return false;
                return Native.Owner(h)==pid&&SafeTitle(Native.Title(h));
            }
        }catch(Exception){return false;}
    }
    public static void Require(IntPtr h,uint pid){
        if(!Allows(h,pid))throw new InvalidOperationException();
    }
}

static class Finder {
    const string Initials="ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ";
    public static string Key(string s) {
        return Regex.Replace(s.ToLowerInvariant(),@"[^\p{L}\p{N}]",""); 
    }
    public static string Initial(string s) {
        var b=new StringBuilder();
        foreach(char c in s) b.Append(c>='가'&&c<='힣'?Initials[(c-'가')/588]:c);
        return b.ToString();
    }
    public static int Score(Item x,string query) {
        string q=Key(query), n=Key(x.Name);
        if(q=="")return 1;
        if(n==q)return 100;
        if(n.StartsWith(q,StringComparison.Ordinal))return 80;
        if(n.Contains(q))return 60;
        if(Initial(n).Contains(q))return 50;
        if(Key(x.Role).Contains(q))return 40;
        string stem=Regex.Replace(q,@"(버튼|메뉴|탭|입력란)?(을|를|이|가)?(어디야|찾아줘|보여줘|위치알려줘|어딨어|표시해줘)$","");
        return stem.Length>0&&n.Contains(stem)?30:0;
    }
    static readonly Dictionary<CT,string> Roles=new Dictionary<CT,string>{
        {CT.Button,"버튼"},{CT.Edit,"입력란"},{CT.CheckBox,"체크"},{CT.ComboBox,"목록"},
        {CT.Hyperlink,"링크"},{CT.TabItem,"탭"},{CT.MenuItem,"메뉴"},{CT.RadioButton,"옵션"},
        {CT.ListItem,"항목"},{CT.Document,"문서"},{CT.TreeItem,"트리"}};
    public static Item Inspect(AutomationElement e,uint pid) {
        var a=e.Current;
        if(a.ProcessId!=pid||a.IsPassword||a.IsOffscreen||!a.IsEnabled||!Roles.ContainsKey(a.ControlType))return null;
        var r=a.BoundingRectangle;
        if(r.IsEmpty||r.Width<2||r.Height<2||r.Width>32768||r.Height>32768)return null;
        string role=Roles[a.ControlType];
        string name=Regex.Replace((a.Name??"").Trim(),@"\s+"," ");
        if(name=="")name="이름 없는 "+role;
        if(name.Length>180)return null;
        object p;
        string verb="포커스";
        if(a.ControlType!=CT.Edit && a.ControlType!=CT.Document) {
            if(e.TryGetCurrentPattern(TogglePattern.Pattern,out p))verb="전환";
            else if(e.TryGetCurrentPattern(SelectionItemPattern.Pattern,out p))verb="선택";
            else if(e.TryGetCurrentPattern(InvokePattern.Pattern,out p))verb="실행";
        }
        return new Item{El=e,Id=e.GetRuntimeId(),Name=name,Role=role,Verb=verb,
            Area=new Rectangle((int)r.Left,(int)r.Top,(int)r.Width,(int)r.Height)};
    }
    public static List<Item> Scan(IntPtr h,uint pid) {
        Scope.Require(h,pid);
        var root=AutomationElement.FromHandle(h);
        var list=new List<Item>();
        var filter=new OrCondition(Roles.Keys.Select(t=>(Condition)new PropertyCondition(AutomationElement.ControlTypeProperty,t)).ToArray());
        var title=Native.Title(h);
        foreach(AutomationElement e in root.FindAll(TreeScope.Descendants,filter)) {
            try {var x=Inspect(e,pid); if(x!=null){x.WindowTitle=title;list.Add(x);}}
            catch(ElementNotAvailableException) {} catch(InvalidOperationException) {}
            if(list.Count>=300)break;
        }
        return list;
    }
    public static bool Same(Item a,Item b) {
        return b!=null && a.Id!=null && b.Id!=null && a.Id.SequenceEqual(b.Id) && a.Name==b.Name && a.Role==b.Role &&
          a.Verb==b.Verb && a.Area==b.Area;
    }
    public static Item Check(Item x,IntPtr h,uint pid) {
        Scope.Require(h,pid);
        if(x.WindowTitle!=Native.Title(h) || !Same(x,Inspect(x.El,pid)))throw new InvalidOperationException();
        var root=AutomationElement.FromHandle(h);
        var node=x.El;
        for(int i=0;i<80&&node!=null;i++,node=TreeWalker.RawViewWalker.GetParent(node))
            if(Automation.Compare(node,root))return x;
        throw new InvalidOperationException();
    }
    public static string Run(Item x,IntPtr h,uint pid,Func<bool> cancelled=null) {
        if(Native.GetForegroundWindow()!=h)throw new InvalidOperationException();
        Check(x,h,pid);
        Scope.Require(h,pid);
        if(Native.GetForegroundWindow()!=h)throw new InvalidOperationException();
        if(cancelled!=null&&cancelled())throw new OperationCanceledException();
        return Apply(x);
    }
    public static string Apply(Item x) {
        if(x.Verb=="전환") {
            var p=(TogglePattern)x.El.GetCurrentPattern(TogglePattern.Pattern);
            var before=p.Current.ToggleState;
            p.Toggle();
            return p.Current.ToggleState!=before?"변경 확인 · "+p.Current.ToggleState:"변경 미확인 · 다시 실행하기 전 확인하세요.";
        }
        if(x.Verb=="선택") {
            var p=(SelectionItemPattern)x.El.GetCurrentPattern(SelectionItemPattern.Pattern);
            p.Select();
            return p.Current.IsSelected?"선택 확인":"선택 미확인";
        }
        if(x.Verb=="실행") {
            ((InvokePattern)x.El.GetCurrentPattern(InvokePattern.Pattern)).Invoke();
            return "실행 요청 전달 · 대상 앱에서 결과를 확인하세요.";
        }
        x.El.SetFocus();
        return x.El.Current.HasKeyboardFocus?"입력 위치 확인 · 대상 앱에서 입력하세요.":"포커스 미확인";
    }
}

sealed class Ring : Form {
    public Ring(Rectangle area) {
        FormBorderStyle=FormBorderStyle.None; ShowInTaskbar=false;
        StartPosition=FormStartPosition.Manual;
        area.Inflate(5,5);Bounds=area; BackColor=Color.Magenta; TransparencyKey=Color.Magenta;
        TopMost=true;
        var timer=new Timer{Interval=3200};
        timer.Tick+=(s,e)=>{timer.Dispose();Close();};timer.Start();
    }
    protected override bool ShowWithoutActivation {get{return true;}}
    protected override CreateParams CreateParams {get{var p=base.CreateParams;p.ExStyle|=0x08080020;return p;}}
    protected override void OnPaint(PaintEventArgs e) {
        using(var pen=new Pen(Color.FromArgb(0,222,192),4))e.Graphics.DrawRectangle(pen,2,2,Width-5,Height-5);
    }
}

static class Tests {
    public static void Fixture() {
        using(var f=new Form{Text="Skydive · UI test",ShowInTaskbar=false,Size=new Size(360,172)}) {
            var box=new CheckBox{Text="위치 표시",Left=16,Top=12,Width=150};
            f.Controls.Add(box);
            f.Controls.Add(new TextBox{UseSystemPasswordChar=true,AccessibleName="비공개",Left=16,Top=50});
            f.Controls.Add(new Button{Text="저장",Left=16,Top=84});
            var timer=new Timer{Interval=10000};
            timer.Tick+=(s,e)=>Environment.Exit(20);timer.Start();
            f.Shown+=async(s,e)=>{
                try {
                    f.Activate();await Task.Delay(250);
                    var h=f.Handle;Scope.Lab=h;uint owner=Native.Owner(h);
                    var list=await Task.Run(()=>Finder.Scan(h,owner));
                    if(list.Any(x=>x.Name=="비공개")||!list.Any(x=>x.Name=="저장"))Environment.Exit(21);
                    var item=list.First(x=>x.Name=="위치 표시");
                    await Task.Run(()=>Finder.Check(item,h,owner));
                    using(var outline=new Ring(item.Area)){outline.Show();await Task.Delay(180);}
                    string answer;
                    if(Native.GetForegroundWindow()!=h) {
                        bool denied=false;
                        try {await Task.Run(()=>Finder.Run(item,h,owner));}catch(InvalidOperationException){denied=true;}
                        if(!denied||box.Checked||owner!=(uint)Process.GetCurrentProcess().Id)Environment.Exit(22);
                        answer=await Task.Run(()=>Finder.Apply(item));
                        Environment.ExitCode=10;
                    } else answer=await Task.Run(()=>Finder.Run(item,h,owner));
                    if(!box.Checked||!answer.StartsWith("변경 확인"))Environment.Exit(23);
                    f.Controls.Add(new Button{Text="변경 확인",Left=115,Top=84,Width=130});
                    var changed=await Task.Run(()=>Finder.Scan(h,owner));
                    if(Intent.SameOrder(list,changed)||!changed.Any(x=>x.Name=="변경 확인"))Environment.Exit(26);
                    f.Text="Changed";
                    bool blocked=false;
                    try{await Task.Run(()=>Finder.Check(item,h,owner));}catch(InvalidOperationException){blocked=true;}
                    if(!blocked)Environment.Exit(24);
                    f.Close();
                }catch(Exception){Environment.Exit(25);}
            };
            Application.Run(f);
        }
    }
    public static void Run() {
        if(Scope.SafeTitle(" E.M_R - 진료")||Scope.SafeTitle("ＯＣＳ")||Scope.SafeTitle("환 자 목록")||
           !Scope.SafeTitle("월간 경영.xlsx")||Scope.Approved(@"C:\Temp\excel.exe")||
           Scope.Approved(@"C:\Temp\emr.exe")||!Scope.Approved(System.IO.Path.Combine(Environment.SystemDirectory,"notepad.exe")))
            Environment.Exit(6);
        if(Intent.Parse("멈춰")!=":stop"||Intent.Parse("마이크 꺼")!=":stop"||
           Intent.Parse("저장 버튼 찾아 줘")!="저장"||Intent.Parse("두 번째")!=":2"||
           Intent.Parse("다음")!=":next"||Intent.Parse("이전")!=":back"||
           Intent.Parse("정지 해")!=":stop"||Intent.Parse("다시 읽기")!=":scan"||
           Intent.CanAct(new Item{Verb="표시",Role="문자",Name="전송"}))Environment.Exit(4);
        if(Intent.Parse("실행")==":here"||Intent.Parse("전송")==":here")Environment.Exit(5);
        var a=new Item{Name="다른 이름으로 저장",Role="버튼",Id=new[]{7}};
        if(Finder.Score(a,"저장 버튼 찾아줘")==0||Finder.Score(a,"ㅈㅈ")==0||
           Finder.Score(a,"서식")!=0||!Finder.Same(a,a)||
           Finder.Same(a,new Item{Name=a.Name,Role=a.Role,Id=new[]{8}}))
            Environment.Exit(2);
        using(var f=new Pilot()){if(f.Controls.Count<8)Environment.Exit(3);}
    }
}
