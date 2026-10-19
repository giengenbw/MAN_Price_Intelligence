from pathlib import Path
from contextlib import contextmanager
import json, os, shutil, threading
from .db import Database, now, dumps
from .parser import parse_pdf, digest

class System:
    def __init__(self,root):
        self.root=Path(root).resolve()
        for name in ['data/incoming','data/archive','data/quarantine','data/database','data/backups','outputs','models','logs']:
            (self.root/name).mkdir(parents=True,exist_ok=True)
        self.db=Database(self.root/'data/database/man_price.sqlite3')
        self._busy=threading.Lock()
    @contextmanager
    def operation(self):
        if not self._busy.acquire(False): raise RuntimeError('Operation already running')
        lock=self.root/'data/database/operation.lock'
        try: fd=os.open(str(lock),os.O_CREAT|os.O_EXCL|os.O_WRONLY)
        except BaseException:
            self._busy.release();raise RuntimeError('operation.lock exists. See interrupted-operation recovery instructions.')
        try:
            os.write(fd,str(os.getpid()).encode());os.close(fd);yield
        finally: lock.unlink(missing_ok=True);self._busy.release()
    def save_upload(self,name,content):
        if Path(name).name!=name or '/' in name or '\\' in name or not name.lower().endswith('.pdf'): raise ValueError('Unsafe upload name')
        if len(content)>50*1024*1024 or not bytes(content).startswith(b'%PDF-'): raise ValueError('Invalid PDF or size')
        import hashlib
        target=self.root/'data/incoming'/(hashlib.sha256(content).hexdigest()[:12]+'_'+name)
        if not target.exists():
            with target.open('xb') as f: f.write(content)
        return target
    def _persist(self,c,did,p):
        f=p['fields']
        run=c.execute('INSERT INTO parse_runs(document_id,parser_version,created_at,result_json) VALUES (?,?,?,?)',(did,p['parser_version'],now(),dumps(p))).lastrowid
        blocked=any(i['code']=='MULTI_VEHICLE_UNSUPPORTED' for i in p['issues'])
        if not blocked:
            item=c.execute('INSERT INTO vehicle_items(parse_run_id,item_key,fields_json,review_status) VALUES (?,?,?,?)',(run,'vehicle-1',dumps(f),'unreviewed')).lastrowid
            c.execute('INSERT INTO prices(parse_run_id,document_id,vehicle_item_id,currency,quantity,net_unit_price_cents,net_total_price_cents,VAT_rate,VAT_amount_cents,gross_total_price_cents,price_evidence_type,review_status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',(run,did,item,*[f.get(k) for k in ['currency','quantity','net_unit_price_cents','net_total_price_cents','VAT_rate','VAT_amount_cents','gross_total_price_cents']],f.get('business_status','unknown'),'unreviewed'))
        terms={k:v for k,v in f.items() if any(s in k for s in ['payment','delivery','warranty','fixed_price','adjustment'])}
        c.execute('INSERT INTO commercial_terms(parse_run_id,document_id,terms_json) VALUES (?,?,?)',(run,did,dumps(terms)))
        for x in p['configurations']:
            c.execute('INSERT INTO configurations(parse_run_id,document_id,code,raw_description,normalized_description,equipment_category,code_scope,state,parent_code,physical_page_number,payload_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)',(run,did,*[x[k] for k in ['code','raw_description','normalized_description','equipment_category','code_scope','state','parent_code','physical_page_number']],dumps(x)))
            c.execute('INSERT OR IGNORE INTO equipment_dictionary(code,raw_description,normalized_description,code_scope,source_document,mapping_status) VALUES (?,?,?,?,?,?)',(x['code'],x['raw_description'],x['normalized_description'],x['code_scope'],did,'unreviewed'))
            old=c.execute('SELECT 1 FROM equipment_dictionary WHERE code=? AND raw_description<>? AND source_document<>? LIMIT 1',(x['code'],x['raw_description'],did)).fetchone()
            if old: p['issues'].append({'code':'CODE_SEMANTIC_CHANGE','message':x['code']+': descriptions differ across documents; do not merge','severity':'review'})
        for e in p['evidence']:
            c.execute('INSERT INTO field_evidence(parse_run_id,document_id,field_name,physical_page_number,printed_page_number,raw_text,bounding_box,extraction_method,parser_version,validation_status,review_required) VALUES (?,?,?,?,?,?,?,?,?,?,?)',(run,did,e['field_name'],e['physical_page_number'],e['printed_page_number'],e['raw_text'],dumps(e['bounding_box']),e['extraction_method'],p['parser_version'],e['validation_status'],int(e['review_required'])))
        for i in p['issues']: c.execute('INSERT INTO validation_issues(parse_run_id,document_id,code,message,severity) VALUES (?,?,?,?,?)',(run,did,i['code'],i['message'],i['severity']))
        c.execute('UPDATE parse_runs SET result_json=? WHERE id=?',(dumps(p),run))
        return run
    def _import_one(self,path):
        path=Path(path).resolve();h=digest(path)
        existing=self.db.rows('SELECT id FROM documents WHERE file_hash=?',(h,))
        if existing: return {'status':'duplicate','document_id':existing[0]['id']}
        p=parse_pdf(path);f=p['fields'];archive=self.root/'data/archive'/(h+'.pdf')
        if not archive.exists():
            temp=archive.with_suffix('.partial');shutil.copyfile(path,temp)
            if digest(temp)!=h: raise RuntimeError('Archive hash mismatch')
            temp.replace(archive)
        with self.db.connect() as c:
            did=c.execute('INSERT INTO documents(file_hash,source_file,archive_path,imported_at,pdf_kind) VALUES (?,?,?,?,?)',(h,path.name,archive.relative_to(self.root).as_posix(),now(),p['pdf_kind'])).lastrowid
            family=f.get('MAN_document_family');old=c.execute('SELECT case_id FROM document_versions WHERE family=? LIMIT 1',(family,)).fetchone() if family else None
            case=old['case_id'] if old else c.execute('INSERT INTO vehicle_cases(created_at,project_name,review_status) VALUES (?,?,?)',(now(),f.get('project_name'),'unreviewed')).lastrowid
            basis='exact_MAN_family_candidate' if old else 'independent_until_review'
            c.execute('INSERT INTO document_versions(document_id,case_id,family,revision,link_basis,review_status) VALUES (?,?,?,?,?,?)',(did,case,family,f.get('revision'),basis,'unreviewed'))
            c.execute('INSERT INTO case_link_events(document_id,old_case_id,new_case_id,actor,reason,created_at) VALUES (?,?,?,?,?,?)',(did,None,case,'system',basis,now()))
            self._persist(c,did,p)
            c.execute('INSERT INTO audit_log(created_at,actor,action,document_id,details_json) VALUES (?,?,?,?,?)',(now(),'system','import',did,dumps({'hash':h})))
        return {'status':'imported','document_id':did,'new_case':not bool(old),'new_revision':bool(old),'issues':len(p['issues'])}
    def update(self,folder=None,progress=None,cancel=None):
        folder=Path(folder).resolve() if folder else self.root/'data/incoming'
        paths=sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower()=='.pdf')
        s={'uploaded_files':len(paths),'new_files':0,'duplicate_files':0,'new_provisional_cases':0,'new_revisions':0,'parse_failures':0,'review_issues':0,'results':[],'training':'not_enabled_phase_1','champion':'none','qualified_training_samples':0,'new_comparables':'not_enabled_phase_2','negotiation_leads':'configuration_and_terms_review_only'}
        with self.operation():
            before=self.db.rows('SELECT COUNT(*) AS n FROM equipment_dictionary')[0]['n']
            with self.db.connect() as c:
                c.execute("UPDATE import_runs SET status='interrupted' WHERE status='running'")
                run=c.execute('INSERT INTO import_runs(started_at,status) VALUES (?,?)',(now(),'running')).lastrowid
            for n,path in enumerate(paths):
                if cancel and cancel(): s['cancelled']=True;break
                try:
                    r=self._import_one(path)
                    if r['status']=='duplicate': s['duplicate_files']+=1
                    else:
                        s['new_files']+=1;s['new_provisional_cases']+=int(r['new_case']);s['new_revisions']+=int(r['new_revision']);s['review_issues']+=r['issues']
                except Exception as exc:
                    s['parse_failures']+=1
                    try:
                        q=self.root/'data/quarantine'/(digest(path)+'.pdf');shutil.copyfile(path,q)
                        q.with_suffix('.json').write_text(dumps({'source_file':path.name,'reason':str(exc),'retry':'update(quarantine) or copy PDF to incoming'}),encoding='utf-8')
                    except OSError: pass
                    r={'status':'failed','file':path.name,'reason':str(exc)}
                s['results'].append(r)
                if progress: progress(n+1,len(paths),r)
            s['new_dictionary_entries']=self.db.rows('SELECT COUNT(*) AS n FROM equipment_dictionary')[0]['n']-before
            s['status']='cancelled' if s.get('cancelled') else 'completed_with_errors' if s['parse_failures'] else 'completed'
            with self.db.connect() as c: c.execute('UPDATE import_runs SET finished_at=?,status=?,summary_json=? WHERE id=?',(now(),s['status'],dumps(s),run))
        return s
    def reparse(self,did):
        doc=self.db.rows('SELECT * FROM documents WHERE id=?',(did,))[0]
        with self.operation():
            p=parse_pdf(self.root/doc['archive_path']);old,_,_=self.db.effective(did)
            for o in self.db.rows('SELECT DISTINCT field_name FROM manual_overrides WHERE document_id=?',(did,)):
                k=o['field_name']
                if k in p['fields'] and old.get(k)!=p['fields'][k]: p['issues'].append({'code':'OVERRIDE_CONFLICT','message':k+': extraction differs from retained override','severity':'review'})
            with self.db.connect() as c:
                run=self._persist(c,did,p)
                c.execute('INSERT INTO audit_log(created_at,actor,action,document_id,details_json) VALUES (?,?,?,?,?)',(now(),'system','reparse',did,dumps({'parse_run':run})))
        return run
    def documents(self):
        out=[]
        for d in self.db.rows('SELECT * FROM documents ORDER BY id'):
            f,p,r=self.db.effective(d['id']);out.append({**d,**f,'parse_run_id':r,'review_issues':len(p['issues']),'heuristic_quality_score':p['heuristic_quality_score'],'training_eligible':False})
        return out
    def evidence(self,did,field=None):
        _,_,run=self.db.effective(did)
        sql='SELECT e.*,d.source_file,d.file_hash FROM field_evidence e JOIN documents d ON d.id=e.document_id WHERE e.document_id=? AND e.parse_run_id=?';params=[did,run]
        if field: sql+=' AND e.field_name=?';params.append(field)
        return self.db.rows(sql,params)
    def render_evidence(self,eid,output=None):
        import fitz
        e=self.db.rows('SELECT e.*,d.archive_path FROM field_evidence e JOIN documents d ON d.id=e.document_id WHERE e.id=?',(eid,))[0]
        output=Path(output) if output else self.root/'outputs'/f'evidence_{eid}.png'
        with fitz.open(self.root/e['archive_path']) as pdf:
            page=pdf[e['physical_page_number']-1];box=json.loads(e['bounding_box'])
            clip=(fitz.Rect(box)+(-12,-12,12,12)) & page.rect if box else page.rect
            page.get_pixmap(matrix=fitz.Matrix(1.7,1.7),clip=clip).save(output)
        return output
    def link_project(self,did,case_id,reason,actor):
        if not reason.strip() or not actor.strip(): raise ValueError('Reason and actor required')
        with self.operation(),self.db.connect() as c:
            old=c.execute('SELECT case_id FROM document_versions WHERE document_id=?',(did,)).fetchone()
            if not old: raise KeyError(did)
            c.execute('UPDATE document_versions SET case_id=?,link_basis=?,review_status=? WHERE document_id=?',(case_id,'manual: '+reason,'confirmed',did))
            c.execute('INSERT INTO case_link_events(document_id,old_case_id,new_case_id,actor,reason,created_at) VALUES (?,?,?,?,?,?)',(did,old[0],case_id,actor,reason,now()))
            c.execute('INSERT INTO audit_log(created_at,actor,action,document_id,details_json) VALUES (?,?,?,?,?)',(now(),actor,'link_project',did,dumps({'case_id':case_id,'reason':reason})))
    def training_status(self):
        return {'status':'not_enabled','reason':'阶段 1 未启用正式预测；项目、标签及数据质量待审核。','documents':len(self.documents()),'provisional_cases':self.db.rows('SELECT COUNT(*) AS n FROM vehicle_cases')[0]['n'],'qualified_training_samples':0,'champion':None}
