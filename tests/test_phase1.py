"""Real-document regression plus isolated test-only fault fixtures. Never seeds production."""
from pathlib import Path
import copy, json, shutil, sqlite3, zipfile
import pytest
import fitz
from man_price import System
from man_price.parser import parse_pdf, money_cents, german_date, month_range, CODE
from man_price.compare import compare_documents, compare_versions
from man_price.backup import backup, restore
from man_price.export import export_excel, safe_text, german_draft
ROOT=Path(__file__).resolve().parents[1]
EXPECT=json.loads((ROOT/'tests/real_expectations.json').read_text(encoding='utf-8'))

@pytest.fixture(scope='session')
def parsed(): return {e['key']:parse_pdf(ROOT/e['archive_path']) for e in EXPECT}

@pytest.fixture
def system(tmp_path): return System(tmp_path/'workspace')

def load(system,index=0):
    e=EXPECT[index];shutil.copyfile(ROOT/e['archive_path'],system.root/'data/incoming'/e['source_file'])
    return system.update()

@pytest.mark.parametrize('text,expected',[('109.900,00 EUR',10990000),('0,01',1),('1.234.567,89',123456789),('-10,50',-1050)])
def test_german_amount(text,expected): assert money_cents(text)==expected

@pytest.mark.parametrize('text',['109,900.00','abc','10','1.00,00'])
def test_invalid_amount(text):
    with pytest.raises(ValueError): money_cents(text)

def test_date_and_month():
    assert german_date('19.10.2026')=='2026-10-19'
    assert month_range('Februar 2028')==('2028-02-01','2028-02-29')
    with pytest.raises(ValueError): german_date('31.02.2026')

@pytest.mark.parametrize('e',EXPECT,ids=[e['key'] for e in EXPECT])
def test_real_fields(parsed,e):
    p=parsed[e['key']];f=p['fields']
    assert f['net_unit_price_cents']==e['net_unit_price_cents']
    assert f['wheelbase_mm']==e['wheelbase_mm']
    assert (f['delivery_period_start'],f['delivery_period_end'])==(e['delivery_start'],e['delivery_end'])
    assert f['quantity']==1 and f['payment_days']==30
    assert len(p['configurations'])==e['config_count']
    ev=next(x for x in p['evidence'] if x['field_name']=='net_unit_price_cents')
    assert ev['physical_page_number']==e['price_page']
    assert ev['bounding_box'][2]>450  # Includes price, not just label.

@pytest.mark.parametrize('key',['c1181','f1218'])
def test_net_tax_gross(parsed,key):
    f=parsed[key]['fields']
    assert f['net_total_price_cents']+f['VAT_amount_cents']==f['gross_total_price_cents']
    assert f['VAT_rate']=='19.0'
    assert f['business_status']=='pending_signature_review'
    assert f['signature_status']=='not_verified'

def test_no_inferred_offer_total(parsed): assert 'net_total_price_cents' not in parsed['uv0sh']['fields']

def test_advertisement_exclusion(parsed):
    p=parsed['uv0sh'];assert sum(x['page_role']=='advertisement' for x in p['pages'])==2
    assert p['fields']['net_unit_price_cents']==10640000
    assert not any(e['physical_page_number']>17 for e in p['evidence'])

def test_load_scopes(parsed):
    f=parsed['c1181']['fields'];assert f['gross_vehicle_weight_national_kg']==14000
    assert f['gross_vehicle_weight_technical_kg']==16000
    assert 'gross_vehicle_weight_technical_plus_kg' not in f

def test_local_semantics(parsed):
    a=next(c for c in parsed['uv0sh']['configurations'] if c['code']=='ZLS02')
    b=next(c for c in parsed['f1218']['configurations'] if c['code']=='ZLS02')
    assert a['raw_description']!=b['raw_description']
    assert a['code_scope']==b['code_scope']=='document'

def test_adblue_conflict(parsed): assert 'ADBLUE_CONFLICT' in {i['code'] for i in parsed['f1218']['issues']}

def test_all_visible_codes_and_wrapped_descriptions(parsed):
    for p in parsed.values():
        raw={s['text'] for page in p['pages'] for s in page['spans'] if CODE.fullmatch(s['text'])}
        assert raw=={c['code'] for c in p['configurations']}
        assert all(c['parent_code'] is None for c in p['configurations']) # No invented package tree.
    c=next(c for c in parsed['f1218']['configurations'] if c['code']=='0PVD0')
    assert 'Euro 6e plus' in c['raw_description']

def test_restart_and_idempotence(system):
    assert load(system)['new_files']==1
    s2=System(system.root);assert len(s2.documents())==1
    assert s2.update()['duplicate_files']==1
    assert len(s2.db.rows('SELECT * FROM prices'))==1

def test_two_same_models_not_same_project(system):
    load(system,0);load(system,2)
    v=system.db.rows('SELECT * FROM document_versions')
    assert len({x['case_id'] for x in v})==2
    with pytest.raises(ValueError): compare_versions(system,1,2)

def test_override_reparse_and_history(system):
    load(system);before=system.db.rows('SELECT created_at FROM parse_runs')[0]['created_at']
    system.db.override(1,'net_unit_price_cents',10639999,'Test-only correction','tester')
    system.reparse(1)
    assert system.db.effective(1)[0]['net_unit_price_cents']==10639999
    assert system.db.effective(1,as_of=before)[0]['net_unit_price_cents']==10640000
    assert 'OVERRIDE_CONFLICT' in {i['code'] for i in system.db.effective(1)[1]['issues']}
    assert len(system.db.rows('SELECT * FROM manual_overrides'))==1

@pytest.mark.parametrize('field,value',[('net_unit_price_cents',1.5),('quantity',0),('internal_purchase_order','00938658')])
def test_override_validation(system,field,value):
    load(system)
    with pytest.raises(ValueError): system.db.override(1,field,value,'reason','tester')

def test_transaction_rollback(system):
    with pytest.raises(RuntimeError):
        with system.db.connect() as c:
            c.execute('INSERT INTO vehicle_cases(created_at,review_status) VALUES (?,?)',('now','test'))
            raise RuntimeError('fault')
    assert not system.db.rows('SELECT * FROM vehicle_cases')

def test_batch_failure_quarantine_retry(system):
    (system.root/'data/incoming/bad.pdf').write_bytes(b'not a pdf')
    s=load(system);assert s['parse_failures']==1 and s['new_files']==1
    assert len(list((system.root/'data/quarantine').glob('*.json')))==1
    s=system.update();assert s['duplicate_files']==1 and len(system.documents())==1

def test_safe_cancel_and_rerun(system):
    e=EXPECT[0];shutil.copyfile(ROOT/e['archive_path'],system.root/'data/incoming/a.pdf')
    assert system.update(cancel=lambda:True)['status']=='cancelled'
    assert system.update()['new_files']==1

def test_duplicate_click_lock(system):
    with system.operation():
        with pytest.raises(RuntimeError): system.update()
    assert not (system.root/'data/database/operation.lock').exists()

@pytest.mark.parametrize('name',['../x.pdf','C:\\x.pdf','x.exe'])
def test_upload_path_security(system,name):
    with pytest.raises(ValueError): system.save_upload(name,b'%PDF-test')

def test_unknown_scanned_fallback(tmp_path):
    path=tmp_path/'blank.pdf'
    with fitz.open() as d: d.new_page();d.save(path)
    p=parse_pdf(path)
    assert p['pdf_kind']=='scanned'
    assert {'OCR_REQUIRED','UNKNOWN_LAYOUT','PRICE_MISSING'}<={i['code'] for i in p['issues']}
    assert not p['training_eligible']

def test_model_disabled_no_fake_predictions(system):
    load(system);assert system.training_status()['status']=='not_enabled'
    assert not system.db.rows('SELECT * FROM model_predictions')
    assert not system.db.rows('SELECT * FROM model_runs')

def test_backup_restore_drill(system):
    load(system);system.db.override(1,'project_name','Test-only reviewed project','reason','tester')
    path=backup(system)
    with zipfile.ZipFile(path) as z: assert json.loads(z.read('manifest.json'))['includes_original_pdfs']
    system.db.override(1,'project_name','later','reason','tester')
    previous=restore(system,path,'tester')
    assert previous.exists() and system.db.effective(1)[0]['project_name']=='Test-only reviewed project'
    assert system.update()['duplicate_files']==1

def test_backup_traversal_rejected(system,tmp_path):
    path=tmp_path/'evil.zip'
    with zipfile.ZipFile(path,'w') as z: z.writestr('../evil','x')
    with pytest.raises(ValueError): restore(system,path,'tester')

def test_export_amounts_formula_injection_and_privacy(system):
    load(system)
    path=export_excel(system)
    from openpyxl import load_workbook
    w=load_workbook(path);rows=list(w['Prices'].values);keys=rows[0];row=rows[1]
    assert row[keys.index('net_unit_price_EUR')]==106400
    assert w['Prices'].freeze_panes=='A2'
    for text in ['=HYPERLINK("x")',' +cmd','@SUM(A1)','-1+2']: assert safe_text(text).startswith("'")
    draft=german_draft(system,1)
    assert '106.400,00 EUR' in draft
    assert 'champion' not in draft and 'internal_target' not in draft
    assert 'DE75632500300046032386' not in str(list(w['Field_Evidence'].values))

def test_same_family_revision_candidate(system,monkeypatch):
    load(system)
    import man_price.service as service
    original=service.parse_pdf
    # Test-only metadata mutation; never copied into delivered business database.
    def fake(path):
        p=original(path);p['fields']['MAN_document_family']='uv0sh_00938658_A01';p['fields']['revision']=2;return p
    monkeypatch.setattr(service,'parse_pdf',fake)
    load(system,1)
    v=system.db.rows('SELECT * FROM document_versions')
    assert v[0]['case_id']==v[1]['case_id'] and v[1]['review_status']=='unreviewed'

def test_comparison_semantics(system):
    load(system,0);load(system,2)
    diff=compare_documents(system,1,2)
    row=next(r for r in diff['configuration_diff'] if r['code']=='ZLS02')
    assert row['status']=='same_code_different_description'
    assert row['A_pages'] and row['B_pages']
    assert all('absent' not in r['status'] for r in diff['configuration_diff'])
