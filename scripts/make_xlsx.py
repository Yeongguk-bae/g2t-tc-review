import json,urllib.parse
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment,Border,Side
from openpyxl.utils import get_column_letter
BASE='https://my.desk.qcells.com'
def url(k): return f'{BASE}/browse/{k}'
def jql_url(keys): return f'{BASE}/issues/?jql='+urllib.parse.quote(f'key in ({",".join(keys)}) ORDER BY key ASC')
r=json.load(open('res.json'))
rows=[l.rstrip('\n').split('\t') for l in open('all.tsv',encoding='utf-8')]
num=lambda k:int(k.split('-')[1])
hidden={'G2T-2419','G2T-2418','G2T-2409','G2T-2407','G2T-256','G2T-254','G2T-240'}
real={('Site Control From Cloud','Setting from Cloud'),('CAN Driver','Communication Interface'),('Generate The Error Code','Diagnostic Monitor'),('Log Policy','External device log data collection'),('Software Update Speed','Software Update Performance & Time Budget'),('Remote Update Download, Resume & Install Policy','EMS/MPU Software, Container & Boot Update'),('LTE Support','Host Service'),('Azure Communication','Update the data from Cloud'),('Remote Update','UniEP Update Adapter & Installed-Criteria Handling'),('Web Interface','System Log'),('Sanity Check','Real-time device monitoring'),('Web HMI Update','Update Client Interface & Event Mapping'),('Web HMI Update','UniEP Update Adapter & Installed-Criteria Handling'),('Web HMI Update','SW Update feature')}
def isA(i): return (i['t2'],i['E']) in real or (i['t1'],i['F'])==('Energy Control','WebHMI') or (i['t2'],i['E'])==('File creation, naming','External device log data collection')
G={'1':[], 'A':[], 'B':[], 'C':[], 'D':[], 'E':[], 'OK':[]}
for k,t,ag,oth in rows:
    if ag: continue
    if k in hidden: sub,note='권한 밖 링크만 존재','JQL상 링크는 있으나 조회 불가 – 웹에서 확인 필요'
    elif oth: sub,note='Defect 링크만 존재',oth.replace('Defect:','')
    else: sub,note='링크 없음',''
    G['1'].append(dict(k=k,title=t.strip(),sub=sub,note=note))
for i in r['mismatch']: G['A' if isA(i) else 'B'].append(i)
G['C']=r['badformat']; G['D']=r['onetag']; G['E']=r['cosmetic']; G['OK']=r['ok']
for v in G.values(): v.sort(key=lambda i:num(i['k']))

wb=Workbook()
HF=Font(bold=True,color='FFFFFF'); HFill=PatternFill('solid',fgColor='305496')
LF=Font(color='0563C1',underline='single'); RED=PatternFill('solid',fgColor='F8CBAD'); YEL=PatternFill('solid',fgColor='FFF2CC')
thin=Side(style='thin',color='BFBFBF'); BD=Border(left=thin,right=thin,top=thin,bottom=thin)
def link(c,k,text=None):
    c.value=text or k; c.hyperlink=url(k); c.font=LF
def sheet(title,headers,widths):
    ws=wb.create_sheet(title); ws.append(headers)
    for j,w in enumerate(widths,1):
        ws.column_dimensions[get_column_letter(j)].width=w
        c=ws.cell(1,j); c.font=HF; c.fill=HFill; c.alignment=Alignment(horizontal='center',vertical='center',wrap_text=True)
    ws.freeze_panes='A2'; return ws
def finish(ws):
    ws.auto_filter.ref=ws.dimensions
    for row in ws.iter_rows(min_row=1):
        for c in row:
            c.border=BD
            if c.row>1: c.alignment=Alignment(vertical='center',wrap_text=True)

# summary
S=wb.active; S.title='요약'
S['A1']='G2T Embedded TC 검토 결과 (status = TC_READY FOR EXECUTION, 405건)'; S['A1'].font=Font(bold=True,size=14)
c=S['A2']; c.value='원본 JQL 목록 열기'; c.hyperlink=f'{BASE}/issues/?jql='+urllib.parse.quote('project = G2T AND cf[13867] = Embedded AND labels = Embedded AND status = "TC_READY FOR EXECUTION"'); c.font=LF
S['A3']='기준: 대분류 = 연결 AGSRS의 상위 Feature 제목, 중분류 = 상위 Epic 제목 ([SysRS][SIDxxxx] 접두어 제외)'
S.append([]); S.append(['요청','구분','건수','상세 시트','Jira에서 일괄 보기','설명'])
for j in range(1,7): c=S.cell(5,j); c.font=HF; c.fill=HFill; c.border=BD
desc=[('1','SRS 미연결','1','1_SRS미연결','AGSRS 연결 없음 (링크 없음 / Defect만 / 권한 밖 링크)'),
('2','A. 다른 Feature/Epic으로 매핑','A','2A_분류오류','제목의 대/중분류가 실제 SRS 계층과 다른 항목 (실제 분류 오류)'),
('2','B. 명칭 불일치','B','2B_명칭불일치','같은 분류이나 약어(CMC)/축약/구분자/오타 등 명칭 불일치'),
('2','C. 괄호 형식 오류','C','2C_형식오류','"[AC Gen2]Software…][…]" – "[" 누락'),
('2','D. [AC Gen2][xxxx] 형식','D','2D_분류1개','분류 태그가 1개뿐인 제목'),
('2','E. 대소문자/띄어쓰기만 다름','E','2E_표기차이(참고)','예: Web HMI ↔ WebHMI, Azure Communication ↔ Azure communication'),
('2','정상','OK','전체',"규칙과 정확히 일치")]
for req,name,g,sh,d in desc:
    keys=[i['k'] for i in G[g]]
    S.append([req,name,len(keys),sh,'열기' if keys else '',d]); rr=S.max_row
    S.cell(rr,4).hyperlink=f"#'{sh}'!A1"; S.cell(rr,4).font=LF
    if keys and len(keys)<=150: S.cell(rr,5).hyperlink=jql_url(keys); S.cell(rr,5).font=LF
    for j in range(1,7): S.cell(rr,j).border=BD; S.cell(rr,j).alignment=Alignment(vertical='center',wrap_text=True)
for col,w in zip('ABCDEF',[8,32,8,20,18,70]): S.column_dimensions[col].width=w
S.append([]); S.append(['참고']); S.cell(S.max_row,1).font=Font(bold=True)
for t in ['G2T-2431: AGSRS-571 연결 링크 유형이 "Polaris datapoint work item link" (Test 아님)',
          'G2T-2426: AGSRS-507 외에 EWP-2440에도 Test 링크 존재',
          '빨간 셀 = 기대값과 불일치한 분류']: S.append(['',t])

# sheet 1
ws=sheet('1_SRS미연결',['No','G2T','제목','구분','비고(연결 Defect 등)'],[6,12,80,22,40])
for n,i in enumerate(G['1'],1):
    ws.append([n,None,i['title'],i['sub'],i['note']]); link(ws.cell(ws.max_row,2),i['k'])
finish(ws)

H2=['No','G2T','제목','연결 AGSRS','제목 대분류','기대 대분류 (Feature)','Feature','제목 중분류','기대 중분류 (Epic)','Epic','불일치']
W2=[6,12,70,12,24,30,12,32,38,12,12]
def detail(title,items,mark=True,tags=True):
    ws=sheet(title,H2,W2)
    for n,i in enumerate(items,1):
        t1,t2=i.get('t1',''),i.get('t2','')
        b1,b2=i.get('bad1',False),i.get('bad2',False)
        ws.append([n,None,i['title'],None,t1,i['F'],None,t2,i['E'],None,'/'.join(x for x,b in (('대분류',b1),('중분류',b2)) if b)])
        rr=ws.max_row; link(ws.cell(rr,2),i['k']); link(ws.cell(rr,4),i['srs']); link(ws.cell(rr,7),i['fe']); link(ws.cell(rr,10),i['ep'])
        if mark:
            if b1: ws.cell(rr,5).fill=RED
            if b2: ws.cell(rr,8).fill=RED
        if i.get('lt','Test')!='Test': ws.cell(rr,4).fill=YEL
    finish(ws); return ws
detail('2A_분류오류',G['A'])
detail('2B_명칭불일치',G['B'])
detail('2C_형식오류',G['C'])
detail('2D_분류1개',G['D'])
ws=detail('2E_표기차이(참고)',G['E'],mark=False)

# full sheet
ws=sheet('전체',['No','G2T','제목','연결 AGSRS','판정','기대 대분류 (Feature)','기대 중분류 (Epic)'],[6,12,80,12,26,30,38])
lab={'1':'1. SRS 미연결','A':'2-A 분류오류','B':'2-B 명칭불일치','C':'2-C 형식오류','D':'2-D 분류1개','E':'2-E 표기차이','OK':'정상'}
allitems=[(g,i) for g,v in G.items() for i in v]; allitems.sort(key=lambda x:num(x[1]['k']))
for n,(g,i) in enumerate(allitems,1):
    ws.append([n,None,i['title'],None,lab[g],i.get('F',''),i.get('E','')]); rr=ws.max_row
    link(ws.cell(rr,2),i['k'])
    if i.get('srs'): link(ws.cell(rr,4),i['srs'])
    if g in('1','A'): ws.cell(rr,5).fill=RED
    elif g in('B','C','D'): ws.cell(rr,5).fill=YEL
finish(ws)
print({k:len(v) for k,v in G.items()}, len(allitems))
wb.save('G2T_Embedded_TC_검토결과.xlsx')
