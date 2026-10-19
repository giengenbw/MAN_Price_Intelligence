def compare_documents(system,a,b):
    fa,pa,_=system.db.effective(a);fb,pb,_=system.db.effective(b)
    def index(p):
        out={}
        for c in p['configurations']: out.setdefault(c['code'],[]).append(c)
        return out
    aa,bb=index(pa),index(pb);rows=[]
    for code in sorted(set(aa)|set(bb)):
        ac,bc=aa.get(code,[]),bb.get(code,[]);ad={x['raw_description'] for x in ac};bd={x['raw_description'] for x in bc}
        status='same_listed' if ac and bc and ad==bd else 'same_code_different_description' if ac and bc else 'only_A_listed' if ac else 'only_B_listed'
        rows.append({'code':code,'status':status,'A_description':' | '.join(sorted(ad)),'B_description':' | '.join(sorted(bd)),'A_pages':','.join(str(x['physical_page_number']) for x in ac),'B_pages':','.join(str(x['physical_page_number']) for x in bc),'A_document_id':a,'B_document_id':b,'interpretation':'Not listed does not mean absent. Local codes are document-scoped.'})
    ea=system.evidence(a);eb=system.evidence(b)
    fields=[]
    for k in sorted(set(fa)|set(fb)):
        if fa.get(k)!=fb.get(k): fields.append({'field':k,'A':fa.get(k),'B':fb.get(k),'A_evidence_ids':[e['id'] for e in ea if e['field_name']==k],'B_evidence_ids':[e['id'] for e in eb if e['field_name']==k]})
    return {'A':a,'B':b,'configuration_diff':rows,'field_changes':fields,'limitations':'Descriptive only. No same-project claim, no causal price attribution or technical compatibility conclusion.'}

def compare_versions(system,a,b):
    v=system.db.rows('SELECT document_id,case_id FROM document_versions WHERE document_id IN (?,?)',(a,b))
    if len(v)!=2 or v[0]['case_id']!=v[1]['case_id']: raise ValueError('Documents not linked to same provisional project')
    return compare_documents(system,a,b)
