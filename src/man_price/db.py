"""SQLite schema v1, append-only parses and overrides, transactional writes."""
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import sqlite3

def now(): return datetime.now(timezone.utc).isoformat()
def dumps(x): return json.dumps(x,ensure_ascii=False,sort_keys=True)
SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, file_hash TEXT NOT NULL UNIQUE, source_file TEXT NOT NULL, archive_path TEXT NOT NULL, imported_at TEXT NOT NULL, pdf_kind TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS parse_runs(id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES documents(id), parser_version TEXT NOT NULL, created_at TEXT NOT NULL, result_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vehicle_cases(id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, project_name TEXT, review_status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS document_versions(id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL UNIQUE REFERENCES documents(id), case_id INTEGER NOT NULL REFERENCES vehicle_cases(id), family TEXT, revision INTEGER, link_basis TEXT NOT NULL, review_status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vehicle_items(id INTEGER PRIMARY KEY, parse_run_id INTEGER NOT NULL REFERENCES parse_runs(id), item_key TEXT NOT NULL, fields_json TEXT NOT NULL, review_status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS configurations(id INTEGER PRIMARY KEY, parse_run_id INTEGER NOT NULL REFERENCES parse_runs(id), document_id INTEGER NOT NULL REFERENCES documents(id), code TEXT NOT NULL, raw_description TEXT NOT NULL, normalized_description TEXT NOT NULL, equipment_category TEXT, code_scope TEXT NOT NULL, state TEXT NOT NULL, parent_code TEXT, physical_page_number INTEGER NOT NULL, payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS equipment_dictionary(id INTEGER PRIMARY KEY, code TEXT NOT NULL, raw_description TEXT NOT NULL, normalized_description TEXT NOT NULL, code_scope TEXT NOT NULL, source_document INTEGER NOT NULL REFERENCES documents(id), mapping_status TEXT NOT NULL, manual_override INTEGER NOT NULL DEFAULT 0, valid_from TEXT, valid_to TEXT, UNIQUE(code,raw_description,source_document));
CREATE TABLE IF NOT EXISTS prices(id INTEGER PRIMARY KEY, parse_run_id INTEGER NOT NULL REFERENCES parse_runs(id), document_id INTEGER NOT NULL REFERENCES documents(id), vehicle_item_id INTEGER REFERENCES vehicle_items(id), currency TEXT, quantity INTEGER, net_unit_price_cents INTEGER, net_total_price_cents INTEGER, VAT_rate TEXT, VAT_amount_cents INTEGER, gross_total_price_cents INTEGER, price_evidence_type TEXT NOT NULL, review_status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS commercial_terms(id INTEGER PRIMARY KEY, parse_run_id INTEGER NOT NULL REFERENCES parse_runs(id), document_id INTEGER NOT NULL REFERENCES documents(id), terms_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS field_evidence(id INTEGER PRIMARY KEY, parse_run_id INTEGER NOT NULL REFERENCES parse_runs(id), document_id INTEGER NOT NULL REFERENCES documents(id), field_name TEXT NOT NULL, physical_page_number INTEGER NOT NULL, printed_page_number INTEGER, raw_text TEXT NOT NULL, bounding_box TEXT, extraction_method TEXT NOT NULL, parser_version TEXT NOT NULL, validation_status TEXT NOT NULL, review_required INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS validation_issues(id INTEGER PRIMARY KEY, parse_run_id INTEGER NOT NULL REFERENCES parse_runs(id), document_id INTEGER NOT NULL REFERENCES documents(id), code TEXT NOT NULL, message TEXT NOT NULL, severity TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS manual_overrides(id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES documents(id), field_name TEXT NOT NULL, old_json TEXT NOT NULL, new_json TEXT NOT NULL, reason TEXT NOT NULL, actor TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS import_runs(id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT, status TEXT NOT NULL, summary_json TEXT);
CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, document_id INTEGER, details_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS case_link_events(id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES documents(id), old_case_id INTEGER, new_case_id INTEGER NOT NULL REFERENCES vehicle_cases(id), actor TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS configuration_rules(id INTEGER PRIMARY KEY, scope_json TEXT NOT NULL, rule_json TEXT NOT NULL, source TEXT NOT NULL, review_status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS equipment_price_evidence(id INTEGER PRIMARY KEY, code TEXT NOT NULL, amount_cents INTEGER NOT NULL, currency TEXT NOT NULL, grade TEXT NOT NULL CHECK(grade IN ('A','B','C','D','E')), scope_json TEXT NOT NULL, source TEXT NOT NULL, review_status TEXT NOT NULL, uncertainty TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS model_runs(id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, status TEXT NOT NULL, metadata_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS model_predictions(id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, input_json TEXT NOT NULL, model_run_id INTEGER REFERENCES model_runs(id), cutoff TEXT NOT NULL, result_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS negotiation_cases(id INTEGER PRIMARY KEY, case_id INTEGER REFERENCES vehicle_cases(id), created_at TEXT NOT NULL, status TEXT NOT NULL, payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS negotiation_events(id INTEGER PRIMARY KEY, negotiation_case_id INTEGER NOT NULL REFERENCES negotiation_cases(id), created_at TEXT NOT NULL, payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS savings_records(id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES vehicle_cases(id), stage TEXT NOT NULL, baseline_reason TEXT NOT NULL, payload_json TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS evidence_doc_idx ON field_evidence(document_id,parse_run_id);
CREATE INDEX IF NOT EXISTS parses_doc_idx ON parse_runs(document_id,id);
"""
class Database:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as con:
            version=con.execute('PRAGMA user_version').fetchone()[0]
            if version>1: raise RuntimeError('Database newer than this application; upgrade application')
            con.executescript(SCHEMA)
            con.execute('INSERT OR IGNORE INTO schema_migrations VALUES (?,?)',(1,now()))
            con.execute('PRAGMA user_version=1')
    @contextmanager
    def connect(self):
        con=sqlite3.connect(self.path,timeout=30);con.row_factory=sqlite3.Row
        con.execute('PRAGMA foreign_keys=ON')
        try:
            yield con
            con.commit()
        except BaseException:
            con.rollback();raise
        finally: con.close()
    def rows(self,sql,params=()):
        with self.connect() as c: return [dict(r) for r in c.execute(sql,params)]
    def effective(self,document_id,as_of=None):
        with self.connect() as c:
            cutoff=as_of or now()
            r=c.execute('SELECT * FROM parse_runs WHERE document_id=? AND created_at<=? ORDER BY id DESC LIMIT 1',(document_id,cutoff)).fetchone()
            if not r: raise KeyError('No parse known at requested time')
            parsed=json.loads(r['result_json']);fields=parsed['fields'].copy()
            for o in c.execute('SELECT * FROM manual_overrides WHERE document_id=? AND created_at<=? ORDER BY id',(document_id,cutoff)):
                fields[o['field_name']]=json.loads(o['new_json'])
            return fields,parsed,r['id']
    def override(self,document_id,field,value,reason,actor):
        if not reason.strip() or not actor.strip(): raise ValueError('Reason and actor required')
        fields,parsed,_=self.effective(document_id)
        if field not in fields and field not in {'project_name','internal_purchase_order','internal_order','PSP_element','business_status','signature_status','review_status','current_effective_version'}: raise ValueError('Unknown editable field')
        if field.endswith('_cents') and (type(value)!=int or value<0): raise ValueError('Amount must be nonnegative integer cents')
        if field=='quantity' and (type(value)!=int or value<=0): raise ValueError('Quantity must be positive integer')
        if field=='internal_purchase_order' and value is not None:
            import re
            if not re.fullmatch(r'4500\d{6}',str(value)): raise ValueError('Internal PO must start 4500 and have ten digits')
        with self.connect() as c:
            c.execute('INSERT INTO manual_overrides(document_id,field_name,old_json,new_json,reason,actor,created_at) VALUES (?,?,?,?,?,?,?)',(document_id,field,dumps(fields.get(field)),dumps(value),reason,actor,now()))
            c.execute('INSERT INTO audit_log(created_at,actor,action,document_id,details_json) VALUES (?,?,?,?,?)',(now(),actor,'manual_override',document_id,dumps({'field':field,'reason':reason})))
