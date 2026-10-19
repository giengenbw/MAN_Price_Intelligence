import argparse, json
from pathlib import Path
from . import System
from .export import export_excel, export_json_csv, report_html
from .backup import backup

def main():
    p=argparse.ArgumentParser(description='MAN local phase 1')
    p.add_argument('--root',type=Path,default=Path.cwd())
    p.add_argument('command',choices=['init','update','status','export','backup'])
    p.add_argument('--folder',type=Path)
    args=p.parse_args();s=System(args.root)
    if args.command=='update': print(json.dumps(s.update(args.folder),ensure_ascii=False,indent=2))
    elif args.command=='status': print(json.dumps(s.training_status(),ensure_ascii=False,indent=2))
    elif args.command=='export': print(export_excel(s));print(export_json_csv(s));print(report_html(s))
    elif args.command=='backup': print(backup(s))
    else: print(s.db.path)
if __name__=='__main__': main()
