"""Publica catálogo de lectura, sin unir por RPT ni publicar identidades."""
import argparse,collections as C,datetime as dt,functools,gzip,hashlib,importlib.util,json,re
from pathlib import Path
from territorios import N,prov,loc
import clasificar_catalogo as cl
ROOT=Path(__file__).resolve().parent
cl.GENERAL.update({'EX22','EX25','EX26','EX27','EX32'})
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def valid_url(url):return bool(re.match(r'^https://(?:www\.)?boe\.es/',str(url)))
def dump(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()
def coverage(path,minimum):
    s=read(path/'estado.json');day=dt.date(2020,1,1);count=0
    while s.get(day.isoformat(),{}).get('estado') in ('ok','sin_sumario_404','sin_sumario_404_domingo'):
        count+=1;day+=dt.timedelta(days=1)
    if count<minimum:raise ValueError(f'Histórico incompleto: {path.name}, {count} días')
    return {'dias':count,'hasta':(day-dt.timedelta(days=1)).isoformat()}
def load_docs(path,minimum,field):
    files=sorted((path/'documentos').glob('BOE-A-*.json'))
    if len(files)<minimum:raise ValueError(f'Faltan documentos de {path.name}: {len(files)}')
    docs=[read(f) for f in files]
    if any(not isinstance(d.get(field),list) or not d.get('boe_id') for d in docs):raise ValueError(f'Estructura inesperada en {path}')
    return docs
def build(repo,cfg):
    base=cfg['baseline'];cp=repo/'data';ap=repo/'data_adjudicaciones'
    cv=coverage(cp,base['dates']);av=coverage(ap,base['dates'])
    cd=load_docs(cp,base['conditionsDocs'],'puestos');ad=load_docs(ap,base['adjudicationDocs'],'filas')
    spec=importlib.util.spec_from_file_location('adjudicaciones',repo/'recopilar_adjudicaciones.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    affected=module.check_changes(ad)
    compiled={k:re.compile(v) for k,v in cfg['patterns'].items()}
    @functools.lru_cache(maxsize=40000)
    def hits(s):return frozenset(k for k,p in compiled.items() if p.search(N(s)))
    def org(s,t='',m=''):
        a,b,c=hits(s),hits(t),hits(m)
        # When explicit unit evidence exists, require no incompatible named organisation.
        if len(a|b|c)>1:return None
        return next(iter(a|b|c),None)
    geos=C.defaultdict(set);provinces=set()
    def variant(p,l):return {N(l),N(l+' '+p),N(p+' '+l),N(p+' - '+l)}
    for p,l,raw in cfg['geoPairs']:
        provinces.add(p)
        for v in variant(p,l)|variant(p,raw):geos[v].add((p,l))
    for d in cd:
        for r in d['puestos']:
            p,l=prov(r['provincia']),loc(r['localidad'])
            if p in provinces and l and p!=l and N(l) not in provinces and len(l)<80 and not l.startswith(p+' ') and not l.endswith(' '+p):
                for v in variant(p,l):geos[v].add((p,l))
    def geo(p,l,orig=''):
        p=prov(p);ln=loc(l);options=set()
        for v in {N(l),N(orig),N(ln)}:
            for a,b in geos.get(v,[]):
                if not p or p not in provinces or a==p:options.add((a,b))
        if p in provinces and (p,ln) in geos.get(N(ln),set()):return p,ln
        if len(options)==1:return next(iter(options))
        return None,None
    rows=[];mob=[];audit=C.Counter();groups=C.Counter();docs={};seen=set()
    ss_call='BOE-A-2026-3113';ss_adj='BOE-A-2026-21459'
    call_refs={d['boe_id'] for d in ad if d.get('tipo')=='cambio' and any(r.get('id')==ss_call for r in d.get('anteriores',[]))}
    ss_ok=not (call_refs-set(cfg['ssCallCorrections']))
    for d in cd:
        t=d['titulo']
        if d['boe_id']==ss_call:continue
        for r in d['puestos']:
            unit=r['unidad_publicada'];m=N(r['ministerio_publicador']);a=org(unit,t,r['ministerio_publicador'])
            p,l=geo(r['provincia'],r['localidad'],r['ubicacion_original'])
            if not p or not l:audit['Convocatoria sin territorio inequívoco']+=1;continue
            if not a and (hits(unit) or hits(t) or hits(r['ministerio_publicador']) or not m.startswith('MINISTERIO') or not N(unit)):
                audit['Organismo ambiguo/no identificado']+=1;continue
            if not valid_url(r['url_fuente']):audit['Fuente inválida']+=1;continue
            for g in ('C1','C2'):
                category,_=cl.classify(r,g)
                if category!='CANDIDATO_GENERAL' or r['administracion'] not in {'AE','A1','A3','AM','A5'} or re.search(r'\b(?:TPS|C81|C83)\b',N(r['observaciones'])):continue
                ident=(g,r['boe_id'],r['orden'],a,m,p,l,N(unit),r['denominacion'],r['funciones'],r['url_fuente'])
                if ident in seen:continue
                seen.add(ident);groups[a or m]+=1
                rows.append([g,a or '',m,p,l,unit,r['denominacion'],r['fecha_publicacion'],r['boe_id'],str(r['orden']),r['funciones'],r['atencion_publico'],r['evidencia_atencion'],r['url_fuente'],r['cuerpos_clave'],r['subgrupos_admitidos'],r['observaciones'],r['nivel'],r['ministerio_publicador'],r['provincia'],r['localidad'],r['ubicacion_original']])
                docs[r['boe_id']]=t
    for d in ad:
        bid=d['boe_id']
        if bid==ss_adj:continue
        changes=affected.get(bid,{})
        for r in d['filas']:
            order=str(r['orden']);short=order.split('/')[-1].strip()
            if any(not orders or short in orders for orders in changes.values()):continue
            if r['clasificacion']!='Cuerpo objetivo' or r['estado_publicado']!='Adjudicada':continue
            g=r['cuerpo_objetivo']
            if g not in ('C1','C2'):continue
            du,dl,ou,ol=[r[k] for k in ('organismo_destino_literal','ubicacion_destino_literal','organismo_cese_literal','ubicacion_cese_literal')]
            a,b=org(du),org(ou)
            if not a and not b:continue
            pa,la=geo('',dl);pb,lb=geo('',ol);url=r['url_fuente']
            if not valid_url(url):continue
            delta=r['variacion_nivel']
            if not isinstance(delta,int):delta=None
            mob.append([g,a or '',pa or '',la or '',b or '',pb or '',lb or '',r['relacion_puestos'],delta,bid,r['fecha_publicacion'],order,du,dl,ou,ol,url,'Sin cambio detectado para esta fila'])
    if ss_ok:ss=cfg['ss']
    else:ss=[];audit['Suplemento convocatoria SS retirado por nueva corrección']+=1
    if set(affected.get(ss_adj,{}))==set(cfg['ssCorrections']):mob.extend(cfg['ssMobility'])
    else:audit['Suplemento adjudicaciones SS retirado: referencias distintas']+=1
    stats={'rows':len(rows),'mobility':len(mob),'ss':len(ss),'audit':dict(audit),'organisms':dict(groups)}
    meta={'schema':2,'fecha_desde':'2020-01-01','fecha_hasta':min(cv['hasta'],av['hasta']),'convocatorias':{**cv,'documentos':len(cd)},'adjudicaciones':{**av,'documentos':len(ad)}}
    obj={k:cfg[k] for k in ('patterns','provinceAliases','localityAliases','conditions')}
    for k in ('salaryTables','offices','sourceStatus','activity'):
        obj[k]=cfg.get(k,{} if k in ('salaryTables','sourceStatus') else [])
    locator=repo/'data_normativa'/'indice.json'
    if locator.exists():
        state=read(locator);obj['sourceCandidates']=[r for r in state.get('sources',{}).values() if len(r)==5 and valid_url(r[4]) and r[0] in ('AGE',*cfg['patterns'])]
        obj['sourceStatus']['locatorDays']=sum(v=='ok' for v in state.get('days',{}).values())
    else:obj['sourceCandidates']=[]
    legends=repo/'data_normativa'/'claves.json'
    obj['observations']=dict(cfg.get('observations',{}))
    if legends.exists():
        for bid,v in read(legends).items():
            if v.get('state')=='ok' and v.get('definitions') and valid_url(v.get('url','')):
                obj['observations'][bid]=v['definitions']
    obj.update(records=rows,mobility=mob,ss=ss,documents=docs,stats=stats,meta=meta)
    return obj
def main():
    p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,default=ROOT);p.add_argument('--output',type=Path);args=p.parse_args()
    out=args.output or args.repo/'catalogo_publicado';obj=build(args.repo,read(ROOT/'catalogo_config.json'))
    raw=dump(obj);compressed=gzip.compress(raw,compresslevel=6,mtime=0)
    if len(raw)>100_000_000 or len(compressed)>25_000_000:raise ValueError('Catálogo supera límite compatible con web')
    manifest={**obj['meta'],'sha256':hashlib.sha256(compressed).hexdigest(),'bytes':len(compressed),'registros':len(obj['records']),'adjudicaciones_filas':len(obj['mobility']),'suplemento_ss':len(obj['ss'])}
    if (out/'manifest.json').exists():
        old=read(out/'manifest.json')
        for k in ('convocatorias','adjudicaciones'):
            if manifest[k]['hasta']<old[k]['hasta'] or manifest[k]['documentos']<old[k]['documentos']:raise ValueError('Cobertura regresiva; se conserva catálogo previo')
    out.mkdir(parents=True,exist_ok=True)
    (out/'data.json.gz').write_bytes(compressed)
    (out/'manifest.json').write_bytes(dump(manifest)+b'\n')
    print(json.dumps(manifest,ensure_ascii=False,indent=2));print('Auditoría:',obj['stats']['audit'])
if __name__=='__main__':main()
