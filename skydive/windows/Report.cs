using System;
using System.Drawing;
using System.Windows.Forms;
using System.Globalization;
using System.IO;

// User-launched only. Background tasks use the separate console binary.
sealed class Report : Form {
    TextBox source=new TextBox(),sheet=new TextBox();
    DateTimePicker day=new DateTimePicker();
    Label status;
    T Place<T>(T c,int x,int y,int w,int h) where T:Control {
        c.SetBounds(x,y,w,h);Controls.Add(c);return c;
    }
    Label Note(string text,int y,int height){
        return Place(new Label{Text=text,ForeColor=Color.FromArgb(202,218,237)},24,y,570,height);
    }
    Button ActionButton(string name,int x,int y,int w){
        var b=Place(new Button{Text=name,FlatStyle=FlatStyle.Flat,ForeColor=BackColor,BackColor=Color.FromArgb(106,231,198)},x,y,w,38);
        b.FlatAppearance.BorderSize=0;return b;
    }
    Report(){
        Text="Skydive 3.1  |  매출 분석";
        Font=new Font("맑은 고딕",10);BackColor=Color.FromArgb(16,37,65);ForeColor=Color.White;
        ClientSize=new Size(620,436);FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=false;
        AutoScaleMode=AutoScaleMode.Font;
        var title=Note("SKYDIVE    /    월간 매출 브리핑",22,42);
        title.Font=new Font(Font.FontFamily,16,FontStyle.Bold);title.ForeColor=Color.FromArgb(106,231,198);
        Note("날짜 · 부서(선택) · 매출액(원)만 있는 일별 집계표를 선택하세요.\n개인정보가 없는 로컬 XLSX 또는 UTF-8 CSV 파일을 사용하세요.",77,60);
        Place(source,24,151,450,32);
        ActionButton("파일 선택",488,145,106).Click+=(s,e)=>{
            using(var d=new OpenFileDialog{Filter="일별 집계표|*.xlsx;*.csv",RestoreDirectory=true})
                if(d.ShowDialog(this)==DialogResult.OK){source.Text=d.FileName;sheet.Clear();}
        };
        Note("기준일                                      시트 이름 (여러 시트가 있을 때)",202,28);
        day.Format=DateTimePickerFormat.Custom;day.CustomFormat="yyyy-MM-dd";
        Place(day,24,232,205,32);Place(sheet,277,232,317,32);
        ActionButton("새 HTML 보고서 저장",24,290,570).Click+=(s,e)=>{
            var cutoff=day.Value.ToString("yyyy-MM-dd",CultureInfo.InvariantCulture);
            using(var d=new SaveFileDialog{FileName="Skydive-"+cutoff+".html",Filter="HTML 보고서|*.html",RestoreDirectory=true,OverwritePrompt=false}){
                if(d.ShowDialog(this)!=DialogResult.OK)return;
                try{status.Text="저장 완료   "+Revenue.Save(source.Text,cutoff,d.FileName,sheet.Text.Trim()==""?null:sheet.Text.Trim());}
                catch(Exception ex){status.Text=Revenue.Error(ex);}
            }
        };
        status=Note("원본은 읽기 전용입니다. 저장 후 보고서를 자동으로 열지 않습니다.",354,76);
    }
    [STAThread]static void Main(){
        Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Report());
    }
}
