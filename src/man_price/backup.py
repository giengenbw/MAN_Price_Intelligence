from pathlib import Path
from datetime import datetime, timezone
import json, shutil, sqlite3, tempfile, zipfile
from .parser import digest
from .db import dumps, now

def backup(system,output=None,include_pdfs=True):
    output=Path(output) if output else system.root/'data/backups'/('backup_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')+'.zip')
    with system.operation(),tempfile.TemporaryDirectory() as td:
        dbfile=Path(td)/'man_price.sqlite3'
        with sqlite3.connect(system.db.path) as src,sqlite3.connect(dbfile) as dst: src.backup(dst)
        manifest={'schema_version':1,'includes_original_pdfs':include_pdfs,'files':system.db.rows('SELECT file_hash,source_file,archive_path FROM documents'),'encryption':'none','models':'No models in phase 1'}
        with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
            z.write(dbfile,'data/database/man_price.sqlite3')
            for name in ['config.example.yaml','config.yaml','requirements.txt']:
                if (system.root/name).exists(): z.write(system.root/name,name)
            z.writestr('manifest.json',dumps(manifest))
            if include_pdfs:
                for d in manifest['files']: z.write(system.root/d['archive_path'],d['archive_path'])
    return output

def restore(system,path,actor):
    if not actor.strip(): raise ValueError('Actor required')
    with tempfile.TemporaryDirectory() as td:
        temp=Path(td)
        with zipfile.ZipFile(path) as z:
            if sum(i.file_size for i in z.infolist())>2*1024**3: raise ValueError('Backup too large')
            for info in z.infolist():
                p=Path(info.filename)
                if p.is_absolute() or '..' in p.parts or '\\' in info.filename: raise ValueError('Unsafe backup path')
                allowed=info.filename in {'manifest.json','data/database/man_price.sqlite3','config.example.yaml','config.yaml','requirements.txt'} or (info.filename.startswith('data/archive/') and p.suffix=='.pdf' and len(p.parts)==3)
                if not allowed: raise ValueError('Unexpected backup member')
                target=temp/p;target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(info) as src,target.open('wb') as dst: shutil.copyfileobj(src,dst)
        manifest=json.loads((temp/'manifest.json').read_text(encoding='utf-8'))
        dbfile=temp/'data/database/man_price.sqlite3'
        with sqlite3.connect(dbfile) as c:
            if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise ValueError('Invalid backup database')
            if c.execute('PRAGMA user_version').fetchone()[0]!=1: raise ValueError('Unsupported backup schema')
            dbfiles=c.execute('SELECT file_hash,archive_path FROM documents').fetchall()
        for h,rel in dbfiles:
            p=Path(rel)
            if p.parts[:2]!=('data','archive') or len(p.parts)!=3 or p.name!=h+'.pdf': raise ValueError('Unsafe archive reference')
            source=temp/p if (temp/p).exists() else system.root/p
            if not source.exists() or digest(source)!=h: raise ValueError('Original PDF missing or hash mismatch')
        previous=backup(system,include_pdfs=True)
        with system.operation():
            for h,rel in dbfiles:
                if (temp/rel).exists(): shutil.copyfile(temp/rel,system.root/rel)
            with sqlite3.connect(dbfile) as src,sqlite3.connect(system.db.path) as dst: src.backup(dst)
            with system.db.connect() as c: c.execute('INSERT INTO audit_log(created_at,actor,action,details_json) VALUES (?,?,?,?)',(now(),actor,'restore',dumps({'pre_restore_backup':previous.name})))
        return previous
