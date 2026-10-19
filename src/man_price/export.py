"""Allowlisted business exports; integer cents remain authoritative in SQLite."""
from pathlib import Path
from decimal import Decimal
import csv, html, json, re
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.comments import Comment
from .compare import compare_documents
from .db import dumps

def safe_text(value):
    if not isinstance(value,str): return value
    value=re.sub(r'\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}\b','[IBAN redacted]',value)
    value=re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', '[email redacted]',value)
    if value.lstrip().startswith(('=','+','-','@','\t','\r')): value="'"+value
    return value

def datasets(system):
    docs=system.documents();evidence=[];configs=[];quality=[];prices=[];vehicles=[]
    for d in docs:
        did=d['id'];f,p,run=system.db.effective(did)
        ev=system.evidence(did);evidence.extend(ev)
        for c in p['configurations']: configs.append({'document_id':did,'source_file':d['source_file'],**c})
        for i in p['issues']: quality.append({'document_id':did,'source_file':d['source_file'],**i})
        price={'document_id':did,'source_file':d['source_file'],**{k:v for k,v in f.items() if k in ['currency','quantity','business_status','document_date'] or k.endswith('_cents') or k=='VAT_rate'}}
        pe=[e for e in ev if e['field_name']=='net_unit_price_cents'];price['physical_page_number']=pe[-1]['physical_page_number'] if pe else None
        price['file_hash']=d['file_hash'];prices.append(price)
        vehicles.append({'document_id':did,'source_file':d['source_file'],**{k:v for k,v in f.items() if any(x in k for x in ['model','axle','weight','engine','wheelbase','overhang','cab','gearbox','PTO'])}})
    diff=[]
    for i,a in enumerate(docs[:20]):
        for b in docs[i+1:20]: diff.extend(compare_documents(system,a['id'],b['id'])['configuration_diff'])
    doc_keys=['id','source_file','file_hash','document_type','business_status','signature_status','document_date','MAN_document_number','MAN_document_family','revision','project_name','internal_purchase_order','internal_order','PSP_element','heuristic_quality_score','review_issues','training_eligible']
    return {'Documents':[{k:d.get(k) for k in doc_keys} for d in docs], 'Vehicles':vehicles,'Prices':prices,'Configurations':configs,'Configuration_Diff':diff,'Version_History':system.db.rows('SELECT * FROM document_versions'),'Equipment_Dictionary':system.db.rows('SELECT * FROM equipment_dictionary'),'Field_Evidence':evidence,'Data_Quality':quality,'Manual_Review':system.db.rows('SELECT * FROM manual_overrides'),'Update_Log':system.db.rows('SELECT * FROM import_runs'),'Model_Evaluation':[system.training_status()]}

def export_excel(system,output=None):
    output=Path(output) if output else system.root/'outputs/MAN_Phase1_Analysis.xlsx'
    data=datasets(system);wb=Workbook();wb.remove(wb.active)
    for name,rows in data.items():
        ws=wb.create_sheet(name);ws.sheet_view.showGridLines=False
        keys=list(dict.fromkeys(k for r in rows for k in r)) if rows else ['status']
        ws.append([k.replace('_cents','_EUR') for k in keys])
        for r in rows:
            values=[]
            for k in keys:
                v=r.get(k)
                if isinstance(v,(dict,list)): v=dumps(v)
                if k.endswith('_cents') and v is not None: v=float(Decimal(v)/100)
                values.append(safe_text(v))
            ws.append(values)
        if not rows: ws.append(['No records in phase 1'])
        ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
        for cell in ws[1]: cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='17365D');cell.alignment=Alignment(wrap_text=True)
        ws.row_dimensions[1].height=32
        for col,k in enumerate(keys,1):
            from openpyxl.utils import get_column_letter
            width=58 if any(s in k for s in ['description','raw_text','message']) else 24
            ws.column_dimensions[get_column_letter(col)].width=width
            for row in range(2,ws.max_row+1):
                cell=ws.cell(row,col);cell.font=Font(color='008000' if name not in ['Data_Quality','Model_Evaluation'] else 'C06000');cell.alignment=Alignment(vertical='top',wrap_text=True)
                if k.endswith('_cents'): cell.number_format='#,##0.00 "EUR";[Red](#,##0.00) "EUR";"-"'
                if name=='Prices' and k.endswith('_cents'):
                    rr=rows[row-2];cell.comment=Comment(f"Source: {rr.get('source_file')}; unit-price reference physical page {rr.get('physical_page_number')}; exact cents: {rr.get(k)}; see Field_Evidence for each amount",'Evidence')
        # Do not fix data row heights: long evidence text must not be clipped.
    wb.save(output);return output

def export_json_csv(system):
    data=datasets(system);out=system.root/'outputs'
    (out/'business_data.json').write_text(dumps(data),encoding='utf-8')
    for name,rows in data.items():
        keys=list(dict.fromkeys(k for r in rows for k in r))
        with (out/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=keys);w.writeheader()
            for r in rows: w.writerow({k:safe_text(dumps(v) if isinstance(v,(dict,list)) else v) for k,v in r.items()})
    return out/'business_data.json'

def report_html(system,output=None):
    output=Path(output) if output else system.root/'outputs/internal_report_zh.html'
    rows=[]
    for d in system.documents():
        rows.append('<tr>'+''.join('<td>'+html.escape(str(d.get(k,'')))+'</td>' for k in ['source_file','document_date','full_model_description','net_unit_price_cents','business_status'])+'</tr>')
    body='<!doctype html><html lang="zh"><meta charset="utf-8"><title>MAN Phase 1</title><style>body{font-family:Arial,sans-serif;margin:35px}table{border-collapse:collapse;width:100%}td,th{padding:10px;border-bottom:1px solid #ddd;text-align:left}@media print{body{margin:12mm}}</style><h1>MAN 阶段 1 内部证据报告</h1><p>全部事实待人工审核。价格单位：欧分。未启用预测、因果估价或已实现节省计算。</p><table><tr><th>来源</th><th>文件日期</th><th>车型</th><th>净单价（欧分）</th><th>状态</th></tr>'+''.join(rows)+'</table><h2>待复核</h2><ul>'
    for d in system.documents():
        _,p,_=system.db.effective(d['id'])
        for i in p['issues']: body+='<li>'+html.escape(d['source_file']+': '+i['message'])+'</li>'
    output.write_text(body+'</ul></html>',encoding='utf-8');return output

def german_draft(system,did):
    f,_,_=system.db.effective(did);ev=system.evidence(did,'net_unit_price_cents')
    amount=f.get('net_unit_price_cents');formatted=(f'{amount/100:,.2f}'.replace(',','X').replace('.',',').replace('X','.')) if amount is not None else 'nicht eindeutig ausgewiesen'
    source=system.db.rows('SELECT source_file FROM documents WHERE id=?',(did,))[0]['source_file'];page=ev[-1]['physical_page_number'] if ev else 'nicht ermittelt'
    return f"Betreff: Rückfragen zu {f.get('MAN_document_number','den Fahrzeugunterlagen')}\n\nGuten Tag,\n\nbitte erläutern Sie die Preisbestandteile und bestätigen Sie, welche Transport- und lokalen Zusatzleistungen enthalten sind. In den Unterlagen {source}, physische Seite {page}, ist ein Preis pro Fahrzeug von {formatted} EUR ausgewiesen.\n\nBitte bestätigen Sie den Lieferzeitraum, die Zahlungsbedingungen sowie die Preisregelung bis zur Auslieferung. Bei abweichenden Standard- und Sonderausstattungen bitten wir um eine eindeutige Bestätigung des gültigen Lieferumfangs und gegebenenfalls der Mehr- oder Minderpreise.\n\nVielen Dank!\n"
