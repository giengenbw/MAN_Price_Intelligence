"""Optional local ipywidgets workbench. No background watcher."""
import json
from pathlib import Path

def workbench(system):
    try:
        import ipywidgets as w
        from IPython.display import display, Image
    except ImportError:
        print('ipywidgets 未安装。核心流程可运行；安装 requirements-notebook.txt 后启用界面。')
        return None
    from .compare import compare_documents
    from .export import export_excel, export_json_csv, report_html, german_draft
    from .backup import backup, restore
    out=w.Output();folder=w.Text(value=str(system.root/'data/incoming'),description='PDF 文件夹',layout=w.Layout(width='95%'))
    upload=w.FileUpload(accept='.pdf',multiple=True);progress=w.IntProgress(min=0,max=1,description='导入进度')
    update=w.Button(description='检查并更新',button_style='primary');refresh=w.Button(description='刷新复核列表')
    doc=w.Dropdown(description='文件');field=w.Text(description='字段');value=w.Textarea(description='新值 JSON');reason=w.Text(description='原因');actor=w.Text(description='操作者')
    save=w.Button(description='保存人工修正');a=w.Dropdown(description='文件 A');b=w.Dropdown(description='文件 B');compare=w.Button(description='文件比较')
    eid=w.IntText(description='证据 ID');eview=w.Button(description='查看证据');export=w.Button(description='导出');back=w.Button(description='备份含 PDF')
    restore_path=w.Text(description='备份路径',layout=w.Layout(width='95%'));restore_ack=w.Checkbox(description='确认恢复覆盖当前数据库（先自动备份）');restore_btn=w.Button(description='恢复备份',button_style='warning')
    reparse=w.Button(description='重新解析所选文件');status=w.Button(description='模型状态');draft=w.Button(description='德语询问草稿')
    controls=[update,refresh,save,compare,eview,export,back,restore_btn,reparse,status,draft]
    def options():
        opts=[(f"{d['id']}: {d['source_file']}",d['id']) for d in system.documents()]
        for dd in [doc,a,b]: dd.options=opts
    def show_review():
        options()
        rows=[]
        for d in system.documents():
            _,p,_=system.db.effective(d['id'])
            rows.extend({'document_id':d['id'],**i} for i in p['issues'])
        print(json.dumps(rows,ensure_ascii=False,indent=2))
    def action(fn):
        def run(_):
            for c in controls: c.disabled=True
            try:
                with out:
                    out.clear_output(wait=True);fn()
            except Exception as exc:
                with out: print(type(exc).__name__+': '+str(exc))
            finally:
                for c in controls: c.disabled=False
        return run
    def do_update():
        items=upload.value.values() if isinstance(upload.value,dict) else upload.value
        for item in items: system.save_upload(item['name'],bytes(item['content']))
        def tick(n,total,result): progress.max=max(total,1);progress.value=n;print(n,total,result['status'])
        # Uploaded files always go to incoming. A different folder can be processed separately.
        selected=Path(folder.value).resolve()
        if items and selected!=system.root/'data/incoming': print('上传文件保存在 incoming；当前将处理所选文件夹。')
        print(json.dumps(system.update(selected,progress=tick),ensure_ascii=False,indent=2));options()
    def do_save():
        system.db.override(doc.value,field.value,json.loads(value.value),reason.value,actor.value);print('人工修正已保存。原始事实和证据不变。')
    def do_export():
        print(export_excel(system));print(export_json_csv(system));print(report_html(system))
    def do_restore():
        if not restore_ack.value: raise ValueError('请先勾选恢复确认')
        print('恢复前备份:',restore(system,Path(restore_path.value),actor.value));options()
    update.on_click(action(do_update));refresh.on_click(action(show_review));save.on_click(action(do_save))
    compare.on_click(action(lambda:print(json.dumps(compare_documents(system,a.value,b.value),ensure_ascii=False,indent=2))))
    eview.on_click(action(lambda:display(Image(filename=str(system.render_evidence(eid.value))))))
    export.on_click(action(do_export));back.on_click(action(lambda:print(backup(system))))
    restore_btn.on_click(action(do_restore));reparse.on_click(action(lambda:print('解析版本:',system.reparse(doc.value))))
    status.on_click(action(lambda:print(system.training_status())));draft.on_click(action(lambda:print(german_draft(system,doc.value))))
    options()
    panel=w.VBox([folder,upload,w.HBox([update,refresh]),progress,doc,field,value,reason,actor,w.HBox([save,reparse]),w.HBox([a,b,compare]),w.HBox([eid,eview]),w.HBox([status,draft,export,back]),restore_path,restore_ack,restore_btn,out])
    display(panel);return panel
