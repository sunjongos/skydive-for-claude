"""Fixed-function XLSX writer. One validated table comes in on stdin, workbook bytes go out."""
import io,json,sys
from datetime import datetime
import xlsxwriter

def build(data):
    buf=io.BytesIO()
    book=xlsxwriter.Workbook(buf,{'in_memory':True,'strings_to_formulas':False,'strings_to_urls':False})
    book.set_properties({'title':'SKYDIVE · 금액 검산','created':datetime(2026,1,1)})
    sheet=book.add_worksheet("금액 검산")
    sheet.hide_gridlines(2)
    sheet.set_tab_color('#5254D9')
    sheet.set_column('A:A',8)
    sheet.set_column('B:B',36)
    sheet.set_column('C:C',13)
    sheet.set_column('D:E',21)
    sheet.set_column('F:F',15)
    sheet.set_column('G:H',19)
    def fmt(bg,fg='#152843',bold=False,size=11,align='left',num=False):
        opt=dict(bg_color=bg,font_color=fg,bold=bold,font_size=size,font_name='맑은 고딕',
                 align=align,valign='vcenter',indent=1 if align!='center' else 0)
        if num:opt['num_format']='#,##0;[Red](#,##0);0'
        return book.add_format(opt)
    navy='#182846'
    title=fmt(navy,'white',True,17)
    mini=fmt(navy,'#87E3E7',True,10)
    header=fmt('#454DBE','white',True,10,'center')
    summary=fmt('#DFF4F1','#006D6B',True,12)
    total=fmt('#DFF4F1','#006D6B',True,12,'right',True)
    note=fmt('#EFF2FA','#405379',False,10)
    groups=[(fmt(bg,align='center'),fmt(bg),fmt(bg,align='right',num=True),
             fmt(bg,'#3443A9',True,11,'right',True)) for bg in ('#FFFFFF','#F3F6FC')]
    sheet.merge_range('A1:H1','SKYDIVE     /     05       ·       금액 검산표',mini)
    sheet.set_row(0,25)
    sheet.merge_range('A2:H2','',title)
    sheet.write_string(1,0,data['title'],title)
    sheet.set_row(1,39)
    sheet.merge_range('A3:H3','단위  원     ·     입력한 수량과 단가를 기준으로 계산합니다. 세금은 별도로 가산하지 않습니다.',note)
    sheet.set_row(2,25)
    sheet.set_row(3,28)
    sheet.write_row(3,0,['순번','항목','수량','단가','금액','자료 번호','원문 금액','차이'],header)
    rows=data['rows']
    for i,(item,qty,price,doc) in enumerate(rows,4):
        center,left,right,amount=groups[i%2]
        sheet.set_row(i,25)
        sheet.write_number(i,0,i-3,center)
        sheet.write_string(i,1,item,left)
        sheet.write_number(i,2,qty,right)
        sheet.write_number(i,3,price,right)
        sheet.write_formula(i,4,'=C%d*D%d'%(i+1,i+1),amount,qty*price)
        sheet.write_number(i,5,doc,center)
        original=data['line_totals'][i-4]
        if original is None:
            sheet.write_blank(i,6,None,right)
            sheet.write_blank(i,7,None,right)
        else:
            sheet.write_number(i,6,original,right)
            sheet.write_formula(i,7,'=E%d-G%d'%(i+1,i+1),right,qty*price-original)
    end=4+len(rows)
    sheet.set_row(end,32)
    sheet.merge_range(end,0,end,3,'전체 합계',summary)
    sheet.write_formula(end,4,'=SUM(E5:E%d)'%end,total,sum(v[1]*v[2] for v in rows))
    sheet.write_blank(end,5,None,summary)
    sheet.set_row(end+1,26)
    for i in [6,7]:sheet.write_blank(end,i,None,summary)
    label='빈 원문 금액은 미제공입니다. 자료별 대조 시트에서 사진별 합계와 전체 금액을 확인하세요.'
    sheet.merge_range(end+1,0,end+1,7,label,note)
    sheet.autofilter(3,0,end-1,7)
    sheet.freeze_panes(4,2)
    sheet.set_landscape()
    sheet.set_paper(9)
    sheet.fit_to_pages(1,0)
    sheet.repeat_rows(0,3)
    sheet.set_footer('&LSKYDIVE 5.1&R&P / &N')
    red=book.add_format(dict(bg_color='#FBE4DE',font_color='#98221A',bold=True))
    sheet.conditional_format(4,7,end-1,7,{'type':'formula','criteria':'=AND(ISNUMBER(H5),H5<>0)','format':red})
    review=book.add_worksheet('자료별 대조')
    review.hide_gridlines(2)
    review.set_tab_color('#13877C')
    review.set_column('A:B',15)
    review.set_column('C:E',22)
    review.merge_range('A1:E1','SKYDIVE     /     05       ·       자료별 대조',mini)
    review.set_row(0,25)
    review.merge_range('A2:E2','자료별 합계 검산',title)
    review.set_row(1,38)
    review.merge_range('A3:E3','차이 = 계산 합계 − 원문 합계     ·     빈칸은 대조할 원문 값이 없는 항목입니다.',note)
    review.set_row(2,27)
    review.write_row(3,0,['자료 번호','항목 수','계산 합계','원문 합계','차이'],header)
    review.set_row(3,27)
    checks=data['source_totals']+[data['expected']]
    for i,reference in enumerate(checks,4):
        final=i==len(checks)+3
        center,left,right,amount=groups[i%2]
        if final:center=summary;right=amount=total
        review.set_row(i,30)
        subset=[row for row in rows if final or row[3]==i-3]
        subtotal=sum(row[1]*row[2] for row in subset)
        if final:
            review.write_string(i,0,'전체',summary)
            counts='=SUM(B5:B%d)'%i
            sums='=SUM(C5:C%d)'%i
        else:
            review.write_number(i,0,i-3,center)
            counts="=COUNTIF('금액 검산'!$F$5:$F$%d,A%d)"%(end,i+1)
            sums="=SUMIF('금액 검산'!$F$5:$F$%d,A%d,'금액 검산'!$E$5:$E$%d)"%(end,i+1,end)
        review.write_formula(i,1,counts,right,len(subset))
        review.write_formula(i,2,sums,amount,subtotal)
        if reference is None:
            for col in (3,4):review.write_blank(i,col,None,right)
        else:
            review.write_number(i,3,reference,right)
            review.write_formula(i,4,'=C%d-D%d'%(i+1,i+1),right,subtotal-reference)
    review.conditional_format(4,4,i,4,{'type':'formula','criteria':'=AND(ISNUMBER(E5),E5<>0)','format':red})
    review.merge_range(i+1,0,i+1,4,'원문 대조 범위     ·     항목 %d/%d건     ·     자료 %d/%d건     ·     전체 합계 %s'%(
        sum(v is not None for v in data['line_totals']),len(rows),sum(v is not None for v in data['source_totals']),
        len(checks)-1,'제공' if data['expected'] is not None else '미제공'),note)
    review.set_row(i+1,28)
    review.freeze_panes(4,1)
    review.fit_to_pages(1,1)
    book.close()
    return buf.getvalue()

def main():
    data=json.loads(sys.stdin.buffer.read(2000001))
    # Libraries are already loaded. Reject unexpected file, network and process operations.
    def limit(event,args):
        if event=='open' or event.startswith(('socket.','subprocess.','os.exec','os.spawn','os.system','ctypes.dlopen','os.startfile')):
            raise PermissionError('file worker')
    # Warm up lazy encodings and imports before sealing this fixed worker.
    build({'title':'검사','rows':[['A',1,1,1]],'expected':1,'source_totals':[1],'line_totals':[1]})
    sys.addaudithook(limit)
    sys.stdout.buffer.write(build(data))
if __name__=='__main__':main()
