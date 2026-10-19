"""Conservative MAN native PDF parser. No network, scripts or inferred prices."""
from pathlib import Path
from decimal import Decimal, InvalidOperation
from datetime import date
import calendar
import hashlib
import re
import fitz

PARSER_VERSION = "man-native-2026/0.1.0"
CODE = re.compile(r"^(?:0P[A-Z0-9]{3}|ZLS\d{2}|ZW\d{3}|ZS[A-Z0-9]{3}|ZFERA|DE[A-Z0-9]{3})$")
MONEY = r"([\d.]+,\d{2})\s*(EUR|€)"
MONTHS = dict(zip(['Januar','Februar','März','April','Mai','Juni','Juli','August','September','Oktober','November','Dezember'],range(1,13)))
HEADINGS = {'Fahrzeug-Charakteristika','Basis-Charakteristika','Zulassung','Dokumente','Anwendungsbereich / Transportaufgaben','Lines, Editions und Pakete','Horizontal - und Vertikallasten','Hinweistexte','Chassis','Fahrzeugrahmen (Radstand, Überhang, ...)','Abgasanlage, Luftansaugung','Batteriekästen, Batterien, Generator','Tanks und Treibstoffleitung','Rahmenanbauteile','Druckluftbremsen, Drucklufterzeugung, Bremssystem','Licht und Signaltöne am Chassis (Rückleuchten, ...)','Antriebsstrang / Fahrwerk','Motor, Motorkühler','Getriebe, Kupplung','Felgen, Reifen','Achsen','Achsführung und Federung','Fahrerhaus','Fahrerhaus und Fahrerhaus Exterieur','Licht und Signaltöne am Fahrerhaus außen (Scheinwerfer, Hupe, ...)','Spiegel und Spiegelersatz','Sitze','Fahrerarbeitsplatz','Klimatisierung Fahrerhaus','Liegenbereich','Fahrerhaus Interieur','Zubehör und Werkzeug','Intelligent Truck','Assistenzsysteme','Infotainment (Radio,...)','Aufbauten / Schnittstellen','Schnittstellen zu Auflieger (zB Sattelkupplung, Bremsanschluss,..)','Schnittstellen zu Anhänger (zB Anhängekupplung, Bremsanschlüsse,...)','Werksaufbauten und Schnittstellen zu Aufbauten (zB Kipperanzeige..)','Anbaugeräte und Schnittstellen zu Anbaugeräten (zB Silokompressor , Frontanbauplatte,...)','Nebenabtriebe','Abschleppen, Bergen und Zurren','Lackierungen','Lackierung Fahrerhaus oben','Lackierung Fahrerhaus unten','Lackierung Chassis','Andere','Zusatzausstattung Werk','Zusatzausstattung lokal','Kundensonderwunsch','Farben','Fahrzeugpreis'}

def money_cents(text):
    value = text.strip().replace('EUR','').replace('€','').replace(' ','')
    if not re.fullmatch(r'-?(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}', value):
        raise ValueError('Expected German amount with two decimals')
    return int(Decimal(value.replace('.','').replace(',','.')) * 100)

def german_date(text):
    d,m,y = map(int,text.strip().split('.'))
    return date(y,m,d).isoformat()

def month_range(text):
    m=re.fullmatch(r'\s*('+'|'.join(MONTHS)+r')\s+(\d{4})\s*',text)
    if not m: raise ValueError('Unknown delivery month')
    month,year=MONTHS[m[1]],int(m[2])
    return date(year,month,1).isoformat(),date(year,month,calendar.monthrange(year,month)[1]).isoformat()

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()

def parse_pdf(path, max_mb=50):
    path=Path(path)
    if path.suffix.lower()!='.pdf' or path.stat().st_size>max_mb*1024*1024:
        raise ValueError('Only PDF up to configured size accepted')
    with path.open('rb') as f:
        if f.read(5)!=b'%PDF-': raise ValueError('Invalid PDF magic')
    result={'parser_version':PARSER_VERSION,'file_hash':digest(path),'fields':{},'evidence':[], 'configurations':[], 'issues':[], 'pages':[]}
    def issue(code,message,severity='review'):
        result['issues'].append({'code':code,'message':message,'severity':severity})
    with fitz.open(path) as pdf:
        if pdf.needs_pass: raise ValueError('Encrypted PDF requires local decryption')
        if len(pdf)>300: raise ValueError('PDF page limit exceeded')
        texts=[]
        for i,page in enumerate(pdf):
            text=page.get_text()
            # PDF coordinates are stored without executing PDF actions.
            spans=[]
            for block in page.get_text('dict')['blocks']:
                for line in block.get('lines',[]):
                    t=''.join(s['text'] for s in line['spans']).strip()
                    if t: spans.append({'text':t,'bbox':list(line['bbox'])})
            printed=re.search(r'(\d+)\s+(\d+)\s*\nSeite\s+von|Seite\s+von\s*\n(\d+)\s+(\d+)',text)
            pn=int(printed[1] or printed[3]) if printed else None
            role='advertisement' if ('MAN DIGITALSERVICES' in text or 'DIE NEUE MAN eTRUCK' in text) else ('terms_appendix' if 'Neuwagen-Verkaufsbedingungen' in text and '(Stand: August 2024)' in text else 'body')
            method='native_text' if len(text.strip())>=40 else 'ocr_required'
            result['pages'].append({'physical_page_number':i+1,'printed_page_number':pn,'page_role':role,'extraction_method':method,'spans':spans})
            texts.append(text)
            if method=='ocr_required': issue('OCR_REQUIRED',f'Page {i+1}: local OCR not enabled; no invented text')
        result['pdf_kind']='native' if all(p['extraction_method']=='native_text' for p in result['pages']) else ('scanned' if all(p['extraction_method']=='ocr_required' for p in result['pages']) else 'mixed')
        def add(field,value,pi,raw,bbox=None):
            result['fields'][field]=value
            if bbox is None:
                hits=pdf[pi].search_for(raw)
                if hits: bbox=[min(r.x0 for r in hits),min(r.y0 for r in hits),max(r.x1 for r in hits),max(r.y1 for r in hits)]
                else:
                    selected=[s['bbox'] for s in result['pages'][pi]['spans'] if s['text'] in raw or raw in s['text']]
                    if selected: bbox=[min(b[0] for b in selected),min(b[1] for b in selected),max(b[2] for b in selected),max(b[3] for b in selected)]
            result['evidence'].append({'field_name':field,'value':value,'physical_page_number':pi+1,'printed_page_number':result['pages'][pi]['printed_page_number'],'raw_text':raw,'bounding_box':bbox,'extraction_method':result['pages'][pi]['extraction_method'],'validation_status':'extracted_unreviewed','review_required':True})
        first=texts[0] if texts else ''
        ident=re.search(r'(?:Bestellnummer|Angebotsnummer):\s*([a-z0-9]+_\d+_A\d+_V\d+)',first,re.I)
        if ident:
            add('MAN_document_number',ident[1],0,ident[0]);add('MAN_document_family',ident[1].rsplit('_V',1)[0],0,ident[0]);add('revision',int(ident[1].rsplit('_V',1)[1]),0,ident[0])
        else: issue('UNKNOWN_LAYOUT','No recognized MAN document identity; manual review required')
        dtype='order_documents' if 'Bestellunterlagen' in first else ('quotation' if re.search(r'\bAngebot\b',first) else 'unknown')
        add('document_type',dtype,0,'Bestellunterlagen' if dtype=='order_documents' else ('Angebot' if dtype=='quotation' else first[:80]))
        add('business_status','pending_signature_review' if dtype=='order_documents' else 'quotation' if dtype=='quotation' else 'unknown',0,'Bestellunterlagen' if dtype=='order_documents' else 'Angebot')
        add('signature_status','not_verified',0,'Bestellunterlagen' if dtype=='order_documents' else 'Angebot')
        dates=re.findall(r'\b\d{2}\.\d{2}\.\d{4}\b',first)
        if len(set(dates))==1: add('document_date',german_date(dates[0]),0,dates[0])
        else: issue('DATE_REVIEW','Document date missing or ambiguous on cover')
        for field,pattern in [('internal_purchase_order',r'\b(4500\d{6})\b'),('internal_order',r'\bA(\d{7})\b'),('PSP_element',r'\bP?(\d{2}-\d{2}-\d{4}(?:-\d{2})?)\b'),('project_name',r'Kommission[^\n]*?für\s+([^\n]+)')]:
            m=re.search(pattern,first)
            if m: add(field,m[1].strip(),0,m[0])
        models=set()
        for pi,text in enumerate(texts):
            if result['pages'][pi]['page_role']!='body': continue
            for m in re.finditer(r'Variantenbeschreibung\s+(TG[A-Z]\s+\d+\.\d+\s+\dx\d\s+[A-Z]+(?:\s+CH)?)',text):
                models.add(m[1])
                if 'full_model_description' not in result['fields']:
                    add('full_model_description',m[1],pi,m[0]);add('vehicle_family',m[1].split()[0],pi,m[0]);add('axle_configuration',re.search(r'\dx\d',m[1])[0],pi,m[0])
            patterns={'MAN_configuration_code':r'MAN-Code\s+(\w+)', 'engine_family':r'Motorenfamilie\s+(\w+)', 'engine_power_kw':r'Motorleistung\s+(\d+)\s*kW','engine_power_ps':r'Motorleistung\s+\d+\s*kW\s*\((\d+)\s*PS\)', 'wheelbase_mm':r'Hauptradabstand\s+(\d+)\s*mm','overhang_mm':r'Überhang\s+(\d+)\s*mm','cab_type':r'Fahrerhaus\s+(Fahrerhaus CC:[^\n]+(?:\nnormalhoch\))?)','data_status_date':r'Datenstand vom:\s*(\d{2}\.\d{2}\.\d{4})'}
            for field,pattern in patterns.items():
                m=re.search(pattern,text)
                if m and field not in result['fields']:
                    value=int(m[1]) if field.endswith(('_mm','_kw','_ps')) else german_date(m[1]) if field.endswith('_date') else re.sub(r'\s+',' ',m[1])
                    add(field,value,pi,m[0])
            if 'Vertikale Lasten' in text and 'Basisdaten' in text:
                for label,prefix in [('Gesamtgewicht','gross_vehicle_weight'),('Vorderachse','front_axle_load'),('Hinterachse','rear_axle_load'),('Anhängelast','trailer_load'),('Gesamtzuggewicht','combination_weight')]:
                    m=re.search(label+r'\s+((?:[\d.]+\s*kg\s*){2,3})',text)
                    if m:
                        for scope,v in zip(['national','technical','technical_plus'],re.findall(r'([\d.]+)\s*kg',m[1])): add(prefix+'_'+scope+'_kg',int(v.replace('.','')),pi,m[0])
            if 'Preiszusammenstellung' in text and 'Zahlungsbedingungen' in text:
                for field,pattern in {'quantity':r'Anzahl\s+(\d+)','net_unit_price_cents':r'Preis pro Fahrzeug\s+'+MONEY,'payment_terms_raw':r'Zahlungsbedingungen\s+(.+?)(?=\n(?:Bankverbindung|Unverbindlicher|Preislegung))','delivery_period_raw':r'Unverbindlicher Lieferzeitraum\s+([^\n]+)'}.items():
                    m=re.search(pattern,text,re.S)
                    if m:
                        value=money_cents(m[1]) if field.endswith('_cents') else int(m[1]) if field=='quantity' else re.sub(r'\s+',' ',m[1]).strip()
                        add(field,value,pi,m[0])
                        if field.endswith('_cents'): add('currency','EUR',pi,m[0])
                m=re.search(r'Preisvorbehalt\s*\n(.*?)(?=\n(?:Bonitätsklausel|Datenstand vom:)|$)',text,re.S)
                if m and m[1].strip(): add('price_adjustment_clause_raw',re.sub(r'\s+',' ',m[1]).strip(),pi,m[0])
                m=re.search(r'Bei diesem (?:Gesamtfahrzeug|Fahrzeug) gilt.*?(?=\nMit dem Zustandekommen|\n\s*Mit dem Zustandekommen)',text,re.S)
                if m: add('warranty_terms_raw',re.sub(r'\s+',' ',m[0]).strip(),pi,m[0])
            if 'Summe Preis gesamt' in text and 'Umsatzsteuer' in text:
                for field,pattern in {'net_total_price_cents':r'Summe Preis gesamt\s+'+MONEY,'VAT_amount_cents':r'Umsatzsteuer\s+[\d.,]+%\s*\+?\s*'+MONEY,'gross_total_price_cents':r'Summe Preis gesamt \(inkl\. Ust\.\)\s*=?\s*'+MONEY,'VAT_rate':r'Umsatzsteuer\s+([\d.,]+)%'}.items():
                    m=re.search(pattern,text)
                    if m: add(field,money_cents(m[1]) if field.endswith('_cents') else str(Decimal(m[1].replace(',','.'))),pi,m[0])
            m=re.search(r'Festpreis\s+(Nein|Ja)',text)
            if m and 'fixed_price_status' not in result['fields']: add('fixed_price_status',m[1],pi,m[0])
        f=result['fields']
        explicit_units={m[1] for pi,tx in enumerate(texts) if result['pages'][pi]['page_role']=='body' for m in re.finditer(r'Preis pro Fahrzeug\s+'+MONEY,tx)}
        if len(explicit_units)>1: issue('MULTI_VEHICLE_UNSUPPORTED','Different explicit unit prices require item-level review','blocking')
        if len(models)>1: issue('MULTI_VEHICLE_UNSUPPORTED','Multiple vehicle variants detected. No automatic vehicle-price assignment.','blocking')
        if 'net_unit_price_cents' not in f: issue('PRICE_MISSING','No explicit vehicle unit price found','blocking')
        if 'delivery_period_raw' in f:
            try:
                a,b=month_range(f['delivery_period_raw']);ev=next(e for e in result['evidence'] if e['field_name']=='delivery_period_raw');add('delivery_period_start',a,ev['physical_page_number']-1,ev['raw_text']);add('delivery_period_end',b,ev['physical_page_number']-1,ev['raw_text']);add('delivery_commitment_type','non_binding',ev['physical_page_number']-1,ev['raw_text'])
            except ValueError: issue('DELIVERY_REVIEW','Unsupported delivery period')
        if 'payment_terms_raw' in f:
            m=re.search(r'(\d+) Tage nach Lieferung',f['payment_terms_raw'])
            if m:
                ev=next(e for e in result['evidence'] if e['field_name']=='payment_terms_raw');add('payment_days',int(m[1]),ev['physical_page_number']-1,ev['raw_text']);add('payment_trigger','delivery',ev['physical_page_number']-1,ev['raw_text'])
        if all(k in f for k in ['net_total_price_cents','VAT_amount_cents','gross_total_price_cents']):
            if f['net_total_price_cents']+f['VAT_amount_cents']!=f['gross_total_price_cents']: issue('TOTAL_MISMATCH','Net + VAT != gross','blocking')
        if all(k in f for k in ['net_total_price_cents','net_unit_price_cents','quantity']):
            if f['net_unit_price_cents']*f['quantity']!=f['net_total_price_cents']: issue('QUANTITY_MISMATCH','Unit x quantity != total','blocking')
        # Preserve original reading order. Codes terminate descriptions; headings reset buffers.
        category='unclassified';pending=[];pending_boxes=[];pending_pages=[]
        for pi,page in enumerate(result['pages']):
            if page['page_role']!='body': continue
            spans=page['spans']
            if sum(bool(CODE.fullmatch(s['text'])) for s in spans)<3: continue
            for span in spans:
                t=span['text'];box=span['bbox']
                if box[1]<85 or box[1]>780 or box[0]<60: continue
                if t in HEADINGS:
                    category=t;pending=[];pending_boxes=[];pending_pages=[];continue
                if CODE.fullmatch(t):
                    desc=re.sub(r'\s+',' ',' '.join(pending)).strip()
                    if desc:
                        boxes=pending_boxes+[box];bb=[min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)]
                        state='without' if re.match(r'ohne\b',desc,re.I) else 'preparation' if 'Vorbereitung' in desc else 'provisional' if 'provisorisch' in desc else 'with' if re.match(r'MIT:',desc,re.I) else 'listed'
                        c={'code':t,'raw_description':desc,'normalized_description':desc,'equipment_category':category,'code_scope':'document' if t.startswith(('ZLS','ZW')) else 'unverified_global','state':state,'physical_page_number':pi+1,'printed_page_number':page['printed_page_number'],'bounding_box':bb,'description_pages':sorted(set(pending_pages+[pi+1])),'mapping_status':'unreviewed','parent_code':None}
                        result['configurations'].append(c)
                        result['evidence'].append({'field_name':'configuration:'+t,'value':desc,'physical_page_number':pi+1,'printed_page_number':page['printed_page_number'],'raw_text':desc+' '+t,'bounding_box':bb,'extraction_method':'native_text','validation_status':'extracted_unreviewed','review_required':True})
                    pending=[];pending_boxes=[];pending_pages=[]
                else:
                    pending.append(t);pending_boxes.append(box);pending_pages.append(pi+1)
            # Carry only a short unfinished description across a page boundary.
            if len(' '.join(pending))>500: pending=[];pending_boxes=[];pending_pages=[]
        for prefix,field in [('Dieselmotor MAN','engine_description'),('MAN PowerMatic','gearbox'),('Nebenabtrieb,','PTO_configuration')]:
            cs=[c for c in result['configurations'] if c['raw_description'].startswith(prefix)]
            if cs:
                add(field,' | '.join(c['raw_description'] for c in cs),cs[0]['physical_page_number']-1,cs[0]['raw_description'],cs[0]['bounding_box'])
        ad=[c for c in result['configurations'] if re.search(r'\d+ l Tankvolumen AdBlue',c['raw_description'])]
        if len({c['raw_description'] for c in ad})>1: issue('ADBLUE_CONFLICT','Different AdBlue volumes explicitly listed; supplier confirmation required')
        if not ident or not models: issue('LAYOUT_REVIEW','Recognized layout incomplete; not eligible for automatic approval','blocking')
        issue('HUMAN_REVIEW','All imported facts remain unreviewed; signature, project linkage and commercial terms require confirmation')
        result['heuristic_quality_score']=sum(k in f for k in ['MAN_document_number','document_date','full_model_description','net_unit_price_cents','quantity','payment_terms_raw','delivery_period_raw'])/7
        result['training_eligible']=False
    return result
