// Offline, aggregate-only reading. No Office interop or desktop dependencies.
using System;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using System.Xml;
using System.Xml.Linq;
using System.Collections.Generic;
using Microsoft.VisualBasic.FileIO;

static class Revenue {
    static readonly CultureInfo Inv=CultureInfo.InvariantCulture;
    static void Need(bool ok,string msg){if(!ok)throw new InvalidDataException(msg);}
    static string[] Split(string s){return s.Split('|');}
    static string Norm(string s){return s.Trim().Replace(" ","").ToLowerInvariant();}
    static int Field(string[] h,string names){
        var ix=Enumerable.Range(0,h.Length).Where(i=>Split(names).Contains(Norm(h[i]))).ToList();
        Need(ix.Count==1,"필수 열이 빠졌거나 중복됐습니다. 날짜, 부서(선택), 매출액(원)만 사용하세요.");
        return ix[0];
    }
    static XDocument Xml(ZipArchive z,string path) {
        var e=z.GetEntry(path);
        Need(e!=null&&e.Length<=24000000,"시트 크기 또는 형식을 확인하세요.");
        using(var s=e.Open())
        using(var r=XmlReader.Create(s,new XmlReaderSettings{DtdProcessing=DtdProcessing.Prohibit,XmlResolver=null,MaxCharactersInDocument=24000000}))
            return XDocument.Load(r);
    }
    static readonly XNamespace X="http://schemas.openxmlformats.org/spreadsheetml/2006/main";
    static string Str(XElement c){
        return string.Concat(c.Descendants(X+"t").Where(x=>x.Parent.Name!=X+"rPh").Select(x=>x.Value));
    }
    static IEnumerable<string[]> Sheet(Stream s,string sheet) {
        using(var z=new ZipArchive(s,ZipArchiveMode.Read,true)){
            Need(z.Entries.Count<=512&&z.Entries.Sum(e=>(decimal)e.Length)<=64000000&&
                 z.Entries.Select(e=>e.FullName).Distinct(StringComparer.OrdinalIgnoreCase).Count()==z.Entries.Count,
                 "중복 항목이 있거나 압축 해제 크기가 너무 큽니다.");
            Need(!z.Entries.Any(e=>e.FullName.StartsWith("xl/externalLinks/",StringComparison.OrdinalIgnoreCase)||
                 e.FullName.EndsWith(".bin",StringComparison.OrdinalIgnoreCase)),"외부 연결과 매크로가 없는 값 전용 파일을 사용하세요.");
            var book=Xml(z,"xl/workbook.xml");
            var tabs=book.Descendants(X+"sheet").Where(t=>sheet==null||(string)t.Attribute("name")==sheet).ToArray();
            Need(tabs.Length==1&&((string)tabs[0].Attribute("state")??"visible")=="visible","분석할 공개 시트 하나를 지정하세요.");
            var id=(string)tabs[0].Attribute(XName.Get("id","http://schemas.openxmlformats.org/officeDocument/2006/relationships"));
            var rel=Xml(z,"xl/_rels/workbook.xml.rels").Root.Elements().Single(t=>(string)t.Attribute("Id")==id);
            string path=(string)rel.Attribute("Target");
            Need(id!=null&&rel.Attribute("TargetMode")==null&&path!=null,"외부 시트는 지원하지 않습니다.");
            path=path.StartsWith("/")?path.Substring(1):"xl/"+path;
            Need(path.StartsWith("xl/worksheets/",StringComparison.Ordinal)&&!path.Contains("..")&&!path.Contains("\\"),"시트 경로 오류");
            var ss=z.GetEntry("xl/sharedStrings.xml")==null?new string[0]:Xml(z,"xl/sharedStrings.xml").Root.Elements(X+"si").Select(Str).ToArray();
            var page=Xml(z,path);
            Need(!page.Descendants(X+"f").Any()&&!page.Descendants(X+"mergeCell").Any(),"수식 또는 병합 셀이 있습니다. 값만 내보내세요.");
            bool old=book.Descendants(X+"workbookPr").Any(x=>(bool?)x.Attribute("date1904")==true);
            int di=-1;
            foreach(var row in page.Descendants(X+"sheetData").Elements(X+"row")){
                var vals=new SortedDictionary<int,string>();
                foreach(var c in row.Elements(X+"c")){
                    string kind=(string)c.Attribute("t")??"n";
                    Need(Split("s|inlineStr|n|d|str").Contains(kind),"오류 값 또는 미지원 셀이 있습니다.");
                    string val=kind=="inlineStr"?Str(c):(string)c.Element(X+"v")??"";
                    if(kind=="s")val=ss[int.Parse(val,Inv)];
                    if(string.IsNullOrWhiteSpace(val))continue;
                    string addr=(string)c.Attribute("r");
                    Need(!string.IsNullOrEmpty(addr)&&addr[0]>='A'&&addr[0]<='C'&&addr.Skip(1).All(char.IsDigit),"A~C열의 집계 자료만 허용합니다.");
                    int col=addr[0]-'A';
                    if(di==col&&kind=="n"){
                        double n;
                        if(double.TryParse(val,NumberStyles.Float,Inv,out n)&&n>=1&&n<2957000&&n==Math.Floor(n))
                            val=DateTime.FromOADate(n+(old?1462:0)).ToString("yyyy-MM-dd",Inv);
                    }
                    vals.Add(col,val);
                }
                if(vals.Count==0)continue;
                Need(vals.Keys.Last()==vals.Count-1,"빈 셀이 있습니다.");
                var cells=vals.Values.ToArray();
                if(di<0)di=Field(cells,Dates);
                yield return cells;
            }
        }
    }
    const string Dates="날짜|일자|진료일자|매출일|매출일자|date";
    static IEnumerable<string[]> Csv(Stream s){
        if(s.ReadByte()!=0xef||s.ReadByte()!=0xbb||s.ReadByte()!=0xbf)s.Position=0;
        using(var r=new TextFieldParser(s,new UTF8Encoding(false,true),false,true)){
            r.SetDelimiters(",");
            while(!r.EndOfData)yield return r.ReadFields();
        }
    }
    static DateTime Day(string s){
        DateTime d;
        Need(DateTime.TryParseExact(s.Trim(),Split("yyyy-MM-dd|yyyy-M-d|yyyyMMdd|yyyy.MM.dd|yyyy/MM/dd|yyyy-MM-dd'T'00:00:00"),Inv,DateTimeStyles.None,out d)&&d.Year>=1905,"날짜를 YYYY-MM-DD로 확인하세요.");
        return d;
    }
    public static string Generate(string source,string cutoff,string sheet,out string summary){
        var end=Day(cutoff);
        var start=new DateTime(end.Year,end.Month,1);
        var before=start.AddMonths(-1);
        var prevEnd=before.AddDays(Math.Min(end.Day,DateTime.DaysInMonth(before.Year,before.Month))-1);
        string ext=Path.GetExtension(source).ToLowerInvariant();
        Need(ext==".xlsx"||(ext==".csv"&&sheet==null),"로컬 XLSX 또는 UTF-8 CSV를 지정하세요.");
        var sums=new SortedDictionary<DateTime,SortedDictionary<string,decimal>>();
        int rows=0,ignored=0;
        string full=Path.GetFullPath(source);
        Need(Local(full),"로컬 일반 파일만 허용합니다.");
        using(var s=new FileStream(full,FileMode.Open,FileAccess.Read,FileShare.Read)){
            Need(s.Length>0&&s.Length<=16000000,"파일은 최대 16 MB입니다.");
            int width=0,di=0,mi=0,ui=-1;
            foreach(var cells in ext==".csv"?Csv(s):Sheet(s,sheet)){
                if(cells.All(string.IsNullOrWhiteSpace))continue;
                if(width==0){
                    width=cells.Length;
                    Need(width==2||width==3,"개인정보와 추가 열을 제외한 집계표만 사용하세요.");
                    di=Field(cells,Dates);
                    mi=Field(cells,"매출|매출액|매출(원)|매출액(원)|진료수익|의료수익|revenue|revenue_krw");
                    if(width==3)ui=Field(cells,"부서|진료과|센터|부서명|department");
                    continue;
                }
                Need(++rows<=60000&&cells.Length==width,"열 수 또는 6만 행 한도를 확인하세요.");
                var d=Day(cells[di]);
                string u=ui<0?"전체":cells[ui].Trim().Normalize();
                Need(System.Text.RegularExpressions.Regex.IsMatch(u,@"\A[가-힣a-zA-Z][가-힣a-zA-Z0-9 ·()_-]{0,29}\z")&&
                     !System.Text.RegularExpressions.Regex.IsMatch(u,@"합계|소계|총계|누계|전체|total|환자|[0-9]{4}",System.Text.RegularExpressions.RegexOptions.IgnoreCase)||ui<0,
                     "부서명 또는 합계 행을 확인하세요.");
                string amount=cells[mi].Trim();
                Need(amount.Length<=22&&System.Text.RegularExpressions.Regex.IsMatch(amount,@"\A-?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.0+)?\z"),"매출액은 정수 원 단위로 입력하세요.");
                decimal value=decimal.Parse(amount,NumberStyles.Number,Inv);
                if(d<before||d>end||(d>prevEnd&&d<start)){ignored++;continue;}
                if(!sums.ContainsKey(d))sums[d]=new SortedDictionary<string,decimal>(StringComparer.OrdinalIgnoreCase);
                Need(!sums[d].ContainsKey(u),"같은 날짜와 부서가 중복됐습니다. 일별로 먼저 합산하세요.");
                sums[d].Add(u,value);
            }
        }
        var now=sums.Keys.Where(d=>d>=start).ToArray();
        var prev=sums.Keys.Where(d=>d<start).ToArray();
        Need(now.Length>0,"기준월에 해당하는 자료가 없습니다.");
        Func<DateTime,decimal> daily=d=>sums[d].Values.Sum();
        decimal a=now.Sum(daily),b=prev.Sum(daily);
        bool paired=prev.Length>0;
        var coverage=sums.Values.First();
        bool consistent=sums.Values.All(v=>v.Count==coverage.Count&&v.Keys.All(coverage.ContainsKey));
        bool exact=now.Length==end.Day&&prev.Length==end.Day&&consistent;
        string delta=paired?Sign(a-b):"비교 불가";
        string rate=!exact?"자료 일수 확인":b<=0?"기준 매출 0 이하":((a-b)/b).ToString("+0.0%;-0.0%;0.0%",Inv);
        summary=string.Format(Inv,"{0:yyyy-MM-dd} 누계 {1}원 · 자료 {2}일 · 전월 차이 {3} · {4}",end,Won(a),now.Length,delta,rate);
        var html=new StringBuilder(@"<!doctype html><html lang='ko'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><meta http-equiv='Content-Security-Policy' content=""default-src 'none'; style-src 'unsafe-inline'""><title>Skydive | 매출 브리핑</title>
<style>*{box-sizing:border-box}body{margin:0 auto;padding:5vw 20px;background:#f3f6fa;max-width:940px;color:#162944;font:16px/1.6 'Malgun Gothic',sans-serif;font-variant-numeric:tabular-nums}header,section{border-radius:18px;padding:24px 30px;margin-bottom:16px}header{background:#102541;color:white}header b{color:#73e8c7;letter-spacing:.13em}h1{font-size:clamp(25px,5vw,42px);margin:8px 0}h2{margin:0 0 14px;font-size:19px}section{background:white;border:1px solid #dce4ef;overflow:auto}small,p{color:#52667c}p{margin:6px 0}header p{color:#cfdfef}table{width:100%;border-collapse:collapse;white-space:nowrap}td,th{padding:8px;text-align:right;border-bottom:1px solid #e4eaf1}td:first-child,th:first-child{text-align:left}th{color:#55697e;font-size:14px}.chart{width:44%;min-width:110px}i{display:block;height:9px;border-radius:3px;margin:4px 0;background:#117e70}i+i{background:#adbdd1}.neg{background:#cc6338}strong{color:#a24722}@media(max-width:550px){header,section{padding:16px}body{font-size:14px;padding:12px}}@media print{tr{break-inside:avoid}body{print-color-adjust:exact}}</style><body><header><b>SKYDIVE &nbsp; / &nbsp; 3.1</b>");
        html.AppendFormat(Inv,"<p>{0:yyyy.MM.dd} – {1:MM.dd} &nbsp; 매출 누계</p><h1>{2}원</h1><div>전월 차이 &nbsp; {3} &nbsp; · &nbsp; {4}</div></header>",start,end,Won(a),delta,rate);
        html.AppendFormat(Inv,"<section><h2>비교 기준</h2><p>이번 달 {0}/{1}일 &nbsp; · &nbsp; 전월 {2:MM.dd} – {3:MM.dd} 중 {4}/{5}일 &nbsp; · &nbsp; 전월 매출 {6}</p>",now.Length,end.Day,before,prevEnd,prev.Length,prevEnd.Day,paired?Won(b)+"원":"자료 없음");
        if(!exact)html.Append("<strong>비교 일수가 다르거나 빈 날짜 또는 부서 누락 가능성이 있어 증감률을 생략했습니다. 차이는 입력된 행의 합계 기준입니다.</strong>");
        html.AppendFormat(Inv,"<p>집계 {0:N0}행 · 기간 밖 {1:N0}행 제외 · 빈 날짜는 0원으로 채우지 않습니다.</p></section>",rows-ignored,ignored);
        if(sums.Values.Any(v=>!v.ContainsKey("전체"))){
            html.Append("<section><h2>부서별 매출 차이</h2><p>단위 원 · 괄호 안은 자료 일수입니다. 한쪽에만 있는 부서는 차이를 표시하지 않습니다.</p><table><tr><th>부서</th><th>이번 달</th><th>전월</th><th>차이</th></tr>");
            var units=sums.Values.SelectMany(v=>v.Keys).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
            Need(units.Count<=100,"부서는 최대 100개입니다.");
            var groups=units.Select(u=>new{Unit=u,A=now.Where(d=>sums[d].ContainsKey(u)).Select(d=>sums[d][u]).ToArray(),B=prev.Where(d=>sums[d].ContainsKey(u)).Select(d=>sums[d][u]).ToArray()});
            foreach(var x in groups.OrderByDescending(t=>t.A.Length*t.B.Length==0?-1:Math.Abs(t.A.Sum()-t.B.Sum())))
                html.AppendFormat("<tr><td>{0}</td><td>{1}</td><td>{2}</td><td>{3}</td></tr>",System.Net.WebUtility.HtmlEncode(x.Unit),Group(x.A),Group(x.B),x.A.Length*x.B.Length==0?"—":Sign(x.A.Sum()-x.B.Sum()));
            html.Append("</table></section>");
        }
        html.Append("<section><h2>일별 매출</h2><p>초록은 이번 달, 회색은 전월, 주황은 음수입니다. 막대 길이는 절댓값 기준입니다.</p><table><tr><th>일</th><th>이번 달 (원)</th><th>전월 (원)</th><th>일별 비교</th></tr>");
        decimal max=Math.Max(1,sums.Keys.Max(d=>Math.Abs(daily(d))));
        for(int i=0;i<end.Day;i++){
            DateTime x=start.AddDays(i),y=before.AddDays(i);
            decimal? va=sums.ContainsKey(x)?daily(x):(decimal?)null,vb=y<start&&sums.ContainsKey(y)?daily(y):(decimal?)null;
            html.AppendFormat("<tr><td>{0:00}</td><td>{1}</td><td>{2}</td><td class='chart'>{3}{4}</td></tr>",i+1,va.HasValue?Won(va.Value):"—",vb.HasValue?Won(vb.Value):"—",Bar(va,max),Bar(vb,max));
        }
        return html.Append("</table></section><small>SKYDIVE 3.1 &nbsp; · &nbsp; 로컬 집계 &nbsp; · &nbsp; 금액과 부서명을 포함한 내부용 보고서</small></body></html>").ToString();
    }
    static string Group(decimal[] x){return x.Length==0?"—":Won(x.Sum())+" ("+x.Length+")";}
    static string Bar(decimal? v,decimal max){return string.Format(Inv,"<i class='{0}' style='width:{1:0.00}%'></i>",v<0?"neg":"",Math.Abs(v??0)*100/max);}
    static string Won(decimal n){return n.ToString("N0",Inv);}
    static string Sign(decimal n){return (n>0?"+":"")+Won(n)+"원";}
    static bool Local(string full){
        if(full.StartsWith(@"\\")||full.IndexOf(':',2)>=0||new DriveInfo(Path.GetPathRoot(full)).DriveType!=DriveType.Fixed)return false;
        for(string p=full;p!=null;p=Path.GetDirectoryName(p))
            if((File.GetAttributes(p)&(FileAttributes.ReparsePoint|FileAttributes.Offline))!=0)return false;
        return true;
    }
    public static string Save(string file,string cutoff,string target,string sheet){
        string message;
        string path=Path.GetFullPath(target);
        Need(path.EndsWith(".html",StringComparison.OrdinalIgnoreCase)&&path.IndexOf(':',2)<0&&Local(Path.GetDirectoryName(path)),"로컬의 새 HTML 경로를 지정하세요.");
        string content=Generate(file,cutoff,sheet,out message);
        using(var s=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None))
        using(var w=new StreamWriter(s,new UTF8Encoding(false)))w.Write(content);
        return message;
    }
    public static string Error(Exception ex){
        if(ex is InvalidDataException&&ex.TargetSite!=null&&ex.TargetSite.DeclaringType==typeof(Revenue))return ex.Message;
        if(ex is IOException)return "파일을 읽거나 저장하지 못했습니다. 기존 보고서와 다른 이름을 사용하세요.";
        return "형식, 경로 또는 파일 접근 권한을 확인하세요.";
    }
#if !DESKTOP
    public static int Main(string[] args){
        Console.OutputEncoding=new UTF8Encoding(false);
        if(args.Length<3||args.Length>4){Console.Error.WriteLine("Skydive-Analyze FILE YYYY-MM-DD NEW.html [SHEET]");return 2;}
        try{Console.WriteLine(Save(args[0],args[1],args[2],args.Length==4?args[3]:null));return 0;}
        catch(Exception ex){Console.Error.WriteLine(Error(ex));return 1;}
    }
#endif
}
