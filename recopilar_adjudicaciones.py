"""Recopilación independiente de resoluciones oficiales de concursos AGE.
No persiste nombres, NRP, DNI ni documentos completos. XML primero.
Los formatos no reconocidos se registran como cobertura incompleta.
"""
import argparse, csv, datetime as dt, json, re, time, unicodedata, urllib.request, urllib.error
from pathlib import Path
from collections import Counter
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

VERSION=2
ROOT=Path(__file__).resolve().parent
BASE='https://www.boe.es'
ID=re.compile(r'BOE-A-\d{4}-\d+')
TARGET={'1135':'C1','1146':'C2'}
FIELDS=['boe_id','convocatoria_boe','fecha_publicacion','ministerio_publicador','orden',
'codigo_rpt_destino','puesto_destino','organismo_destino_literal','ubicacion_destino_literal','nivel_destino',
'subgrupos_admitidos','codigo_rpt_cese','puesto_cese','organismo_cese_literal','ubicacion_cese_literal',
'nivel_cese','codigo_cuerpo','cuerpo_objetivo','subgrupo_adjudicatario','estado_publicado','relacion_puestos',
'variacion_nivel','clasificacion','fuente_cuerpo','metodo','tabla','fila','url_fuente',
'control_correcciones','uso_estadistico','pagina_pdf']
def clean(v): return ' '.join((v or '').split())
def norm(v): return ''.join(x for x in unicodedata.normalize('NFKD',clean(v).upper()) if not unicodedata.combining(x))
def txt(e): return clean(' '.join(e.itertext())) if e is not None else ''
def node(e,k): return txt(e.find(k))
def atomic(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    t=p.with_suffix('.tmp');t.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');t.replace(p)
def load(p,default):return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default
def fetch(url,missing=False):
    for i in range(3):
        try:
            req=urllib.request.Request(url,headers={'Accept':'application/xml, application/pdf','User-Agent':'OpoBrujula-Adjudicaciones/1.0'})
            with urllib.request.urlopen(req,timeout=25) as f:return f.read()
        except urllib.error.HTTPError as e:
            if e.code==404 and missing:return None
            if e.code not in (408,429,500,502,503,504) or i==2:raise
        except (urllib.error.URLError,TimeoutError):
            if i==2:raise
        time.sleep(2**(i+1))
def kind(title):
    s=norm(title)
    if not re.search(r'\bCONCURSOS?\b',s):return ''
    if re.search(r'CONCURSO[- ]OPOSICION|PROFESOR(?:ADO|ES)?|CUERPOS DOCENTES|PERSONAL DOCENTE|TITULARES DE UNIVERSIDAD|CATEDRATICOS',s):return ''
    if re.search(r'\b(CORRIGEN?|CORRECCION|MODIFICAN?|MODIFICACION|ANULAN?|ANULACION|DEJA SIN EFECTO|REVOCA)\b',s) and re.search(r'RESUELVE|RESOLUCION|ADJUDIC',s):return 'cambio'
    if re.search(r'\b(RESUELVE[N]?|ADJUDICA[N]?|RESOLUCION DEFINITIVA)\b',s) and not re.search(r'CONCURSO[- ]OPOSICION|CONCURSO DE TRASLADOS.*(?:DOCENTE|MAESTR|PROFESOR)',s):return 'resolucion'
    return ''
def candidates(raw):
    r=ET.fromstring(raw);code=node(r,'status/code')
    if code and code!='200':raise ValueError('Sumario no válido')
    if r.find('.//sumario') is None and r.tag!='sumario':raise ValueError('Sin sumario')
    out={}
    for sec in r.iter('seccion'):
        if sec.get('codigo') not in ('2A','2B'):continue
        for item in sec.iter('item'):
            id=node(item,'identificador') or item.get('id','')
            title=node(item,'titulo')
            if ID.fullmatch(id) and kind(title):out[id]=title
    return out
def refs(root,which):
    return [{'id':x.get('referencia'),'texto':node(x,'palabra')+' '+node(x,'texto')} for x in root.findall(f'.//referencias/{which}/*') if ID.fullmatch(x.get('referencia',''))]
def compact(s):return re.sub(r'[^A-Z0-9]','',norm(s).upper())
def role(s):
    s=norm(s)
    if 'PERSONAL' in s or 'ADJUDICATARIO' in s:return 'p'
    if 'ADJUDIC' in s or 'DESTINO' in s:return 'd'
    if 'CESE' in s or 'ORIGEN' in s or 'PROCEDENCIA' in s:return 'o'
    return ''
def key(s):
    n=norm(s);c=compact(s)
    if c in ('NRP','NRPCUERPO') or 'APELLID' in n and 'NRP' in c or 'REGISTRODEPERSONAL' in c:return 'persona' if 'APELLID' in n else 'nrp'
    if 'APELLID' in n:return 'persona'
    if n=='NOMBRE':return 'nombre'
    if c in ('CUE','CUERPO','CODIGOCUERPO','CUERPOESCALA'):return 'cuerpo'
    if ('RPT' in c or ('CODIGO' in n and 'PUESTO' in n)):return 'rpt'
    if 'DENOMINACION' in n or 'DESCRIPCION' in n or c in ('PUESTO','PUESTODETRABAJO'):return 'puesto'
    if 'ORGANISMO' in n or 'CENTRO' in n or 'UNIDAD' in n or c in ('MINIST','MINISTERIO'):return 'organismo'
    if 'LOCALIDAD' in n or 'PROVINCIA' in n:return 'ubicacion'
    if 'NIVEL' in n or c in ('NIV','NCD','CD','NV'):return 'nivel'
    if 'SUBGRUPO' in n or 'GRUPO' in n or c in ('GRSB','GR','SB','GRSBGR','SUBG','GSBR','GSRB','GRSUBGR','GRSUBG'):return 'grupo'
    if 'ORDEN' in n or 'ANEXO' in n or c in ('N','NO','NUM','NUMERO','NORD','NOORD','NORDEN'):return 'orden'
    if 'ESTADO' in n or 'RESULTADO' in n:return 'estado'
    return ''
def mapping(groups,headers):
    if len(groups)!=len(headers):return None
    d={}
    for i,(g,h) in enumerate(zip(groups,headers)):
        k=key(h)
        if not g or not k:continue
        k=g+'_'+k
        if k in d:return None
        d[k]=i
    if not {'d_orden','d_puesto','d_nivel','d_ubicacion','o_puesto','o_ubicacion','p_persona'}.issubset(d) or not ({'p_cuerpo','p_nrp'}&d.keys()):return None
    return d
def table_mapping(table):
    head=table.findall('./thead/tr')
    if len(head) not in (2,3):return None
    groups=[]
    for c in head[0]:
        if c.get('rowspan','1')!='1':return None
        groups.extend([role(txt(c))]*int(c.get('colspan','1')))
    if any(c.get('colspan','1')!='1' for c in head[1]):return None
    if len(head)==3:
        if len(head[2])!=1 or 'ESTRUCTURA DEPARTAMENTAL' not in norm(txt(head[2][0])):return None
    elif any(c.get('rowspan','1')!='1' for c in head[1]):return None
    return mapping(groups,[txt(c) for c in head[1]])
def rpt(s):
    m=re.findall(r'\((\d{5,9})\)',s)
    return m[-1] if len(set(m))==1 else ''
def num(s):return int(s) if re.fullmatch(r'\d{1,2}',s) and 1<=int(s)<=30 else ''
def body_code(v,nrp):
    # NRP no sale del proceso de extracción; solo el sufijo de cuerpo explícito.
    c=compact(v)
    if re.fullmatch(r'\d{4}[A-Z]?',c): return c,'Columna CUE'
    m=re.search(r'(?:^|\s)[A-Z](\d{4}[A-Z]?)\s*$',norm(nrp))
    if m:return m.group(1),'Sufijo de cuerpo en NRP'
    return '',''
def specialized(name):
    return bool(re.search(r'\b(INFORMATIC[OA]S?|EXAMINADOR[A]?|PROGRAMADOR[A]?|LABORATORIO|INSPECTOR[A]?|CONDUCTOR[A]?|MECANIC[OA]|ELECTRICISTA|TECNIC[OA] AUXILIAR DE BIBLIOTECAS)\b',norm(name)))
def make_row(vals,m,meta,idx,ri,method='XML'):
    def get(k):return vals[m[k]] if k in m else ''
    order=get('d_orden')
    if not re.fullmatch(r'(?:[A-Z]+\s*/\s*)?\d+(?:[.-]\d+)?',order,re.I):return None
    dst=get('d_puesto');orig=get('o_puesto')
    if not dst or not get('d_ubicacion'):return None
    a=get('d_rpt') or rpt(dst);b=get('o_rpt') or rpt(orig)
    a=a if re.fullmatch(r'\d{5,9}',a) else '';b=b if re.fullmatch(r'\d{5,9}',b) else ''
    marker=norm(get('p_persona') or get('d_estado')).strip(' .-')
    if re.fullmatch(r'(DESIERT[OA]S?|SIN ADJUDICAR|NO ADJUDICAD[OA]|NO CUBIERT[OA]|VACANTE)',marker):state='Desierta / sin adjudicar'
    elif re.fullmatch(r'(ANULAD[OA]|RETIRAD[OA]|SUPRIMID[OA]|EXCLUID[OA])',marker):state='Retirada / anulada'
    elif get('p_persona') and marker not in ('','-','--','NO PROCEDE'):state='Adjudicada'
    else:state='No determinado'
    code,code_source=body_code(get('p_cuerpo'),get('p_nrp')) if state=='Adjudicada' else ('','')
    target=TARGET.get(code,'')
    leveld,levelo=num(get('d_nivel')),num(get('o_nivel'))
    relation='Sin comparar'
    if state=='Adjudicada' and a and b:relation='Mismo RPT' if a==b else 'RPT distinto'
    elif state=='Adjudicada':relation='RPT no comparable'
    classification='Cuerpo objetivo' if target else 'Otro cuerpo o cuerpo no identificado'
    if state!='Adjudicada':classification='Sin adjudicatario identificado'
    if target and get('d_grupo') and target not in re.findall(r'A1|A2|C1|C2|B',norm(get('d_grupo'))):classification='Cuerpo y subgrupo no concordantes'
    if specialized(dst):classification='Puesto especializado excluido'
    return dict(meta,orden=order,codigo_rpt_destino=a,puesto_destino=dst,
       organismo_destino_literal=get('d_organismo'),ubicacion_destino_literal=get('d_ubicacion'),nivel_destino=leveld,
       subgrupos_admitidos=get('d_grupo'),codigo_rpt_cese=b,puesto_cese=orig,
       organismo_cese_literal=get('o_organismo'),ubicacion_cese_literal=get('o_ubicacion'),nivel_cese=levelo,
       codigo_cuerpo=code,cuerpo_objetivo=target,subgrupo_adjudicatario=get('p_grupo') if target else '',
       estado_publicado=state,relacion_puestos=relation,variacion_nivel=leveld-levelo if isinstance(leveld,int) and isinstance(levelo,int) and state=='Adjudicada' else '',
       clasificacion=classification,fuente_cuerpo=code_source,metodo=method,tabla=idx,fila=ri)
def correction_scope(root):
    # Admitir solo correcciones textuales con párrafos de orden inequívoco;
    # no se aplica contenido nuevo, se excluyen esos puestos hasta incorporar el cambio.
    body=root.find('texto');out=[]
    for p in list(body) if body is not None else []:
        s=norm(txt(p))
        if not s:continue
        if p.tag!='p':return []
        m=re.match(r'EN EL PUESTO N\.?[Ooº]?\s*(?:DE\s+)?ORDEN\s+(\d+)\s*[,.:]',s)
        if not m:m=re.match(r'EN LA PAGINA \d+[, ]+EN EL PUESTO ADJUDICADO CON NUMERO DE ORDEN (\d+)\s*[,.:]',s)
        if m:out.append(m.group(1));continue
        if s.startswith(('ADVERTID','MADRID,','CONTRA LA PRESENTE')):continue
        return []
    return sorted(set(out))
def outside_scope(dept,title):
    d=norm(dept);t=norm(title)
    return bool(d.startswith(('COMUNIDAD','COMUNITAT','ADMINISTRACION LOCAL','CONSEJO GENERAL DEL PODER JUDICIAL','TRIBUNAL CONSTITUCIONAL','UNIVERSIDADES')) or
      re.search(r'CUERPOS Y ESCALAS DE GESTION PROCESAL|CUERPO DE LETRADOS DE LA ADMINISTRACION DE JUSTICIA|HABILITACION DE CARACTER NACIONAL|FUNCIONARIOS DE ADMINISTRACION LOCAL',t))
def xml_row(tr,width,m):
    vals=[];state=''
    for c in tr:
        if c.get('rowspan','1')!='1':return None
        span=int(c.get('colspan','1'));v=txt(c)
        if span>1:
            if len(vals)<=m['d_ubicacion'] or not vacant(v):return None
            state=v;vals.extend(['']*span)
        else:vals.append(v)
    if len(vals)!=width:return None
    if state:vals[m['p_persona']]=state
    return vals
def vacant(s):
    return bool(re.fullmatch(r'DESIERT[OA]S?|SIN ADJUDICAR|NO ADJUDICAD[OA]|RETIRAD[OA]|ANULAD[OA]',norm(s).strip(' .-')))
def pdf_rows(pdf_raw,doc):
    """Solo tablas con dos cabeceras explícitas, grupo por geometría.
    No extrae tablas dudosas ni conserva el PDF ni datos personales."""
    import fitz
    rows=[];warnings=[]
    meta={k:doc[k] for k in ('boe_id','convocatoria_boe','fecha_publicacion','ministerio_publicador','url_fuente')}
    with fitz.open(stream=pdf_raw,filetype='pdf') as pdf:
      for i,page in enumerate(pdf):
        t=norm(page.get_text())
        if not ('PUESTO ADJUDICADO' in t and 'PUESTO DE CESE' in t):continue
        from collections import Counter
        dirs=Counter(tuple(round(v) for v in x['dir']) for b in page.get_text('dict')['blocks'] for x in b.get('lines',[]))
        direction=dirs.most_common(1)[0][0] if dirs else (1,0)
        holder=None
        try:
            q=page
            if direction in ((0,-1),(0,1)):
                holder=fitz.open();q=holder.new_page(width=page.rect.height,height=page.rect.width)
                q.show_pdf_page(q.rect,pdf,i,rotate=270 if direction==(0,-1) else 90)
            found=False
            for tabno,table in enumerate(q.find_tables().tables,1):
                cells=table.extract()
                for hi in range(min(5,len(cells)-1)):
                    h1,h2=cells[hi:hi+2]
                    groups=[];current=''
                    for val in h1:
                        if val and clean(val):
                            current=role(val)
                        groups.append(current)
                    # Only group headings aligned to subheaders, not the outer full-page cell.
                    idx=[j for j,x in enumerate(h2) if groups[j] and clean(x)]
                    m=mapping([groups[j] for j in idx],[h2[j] for j in idx])
                    if m is None:continue
                    found=True
                    for ri,r in enumerate(cells[hi+2:],hi+3):
                        vv=[clean(r[j]) for j in idx]
                        if not vv[m['d_orden']]:continue
                        for z in range(len(vv)):
                            if z>m['d_ubicacion'] and vacant(vv[z]):
                                vv[m['p_persona']]=vv[z]
                                if z!=m['p_persona']:vv[z]=''
                        row=make_row(vv,m,meta,tabno,ri,'PDF textual')
                        if row:
                            row['pagina_pdf']=i+1
                            row['url_fuente']=doc['url_pdf']+'#page='+str(i+1)
                            rows.append(row)
                        else:warnings.append(f'PDF página {i+1} fila {ri}: no interpretada')
                    break
            if not found:warnings.append(f'PDF página {i+1}: cabeceras no reconocidas')
        except Exception as e:warnings.append(f'PDF página {i+1}: {type(e).__name__}')
        finally:
            if holder is not None:holder.close()
    return rows,warnings
def parse(raw,id):
    root=ET.fromstring(raw);meta=root.find('metadatos')
    if meta is None or node(meta,'identificador')!=id:raise ValueError('Identificador XML inesperado')
    title=node(meta,'titulo');typ=kind(title);date=node(meta,'fecha_publicacion')
    date=dt.datetime.strptime(date,'%Y%m%d').date().isoformat()
    anteriores=refs(root,'anteriores');posteriores=refs(root,'posteriores')
    previous=[r['id'] for r in anteriores if 'PUBLICA' in norm(r['texto'])] if typ=='resolucion' else []
    info=dict(boe_id=id,convocatoria_boe=previous[0] if len(previous)==1 else '',fecha_publicacion=date,ministerio_publicador=node(meta,'departamento'),url_fuente=f'{BASE}/diario_boe/txt.php?id={id}')
    doc=dict(info,version=VERSION,url_pdf=node(meta,'url_pdf'),titulo=title,tipo=typ,anteriores=anteriores,posteriores=posteriores,ordenes_afectados=[],filas=[],avisos=[],tablas_reconocidas=0)
    if typ=='cambio':
        doc['ordenes_afectados']=correction_scope(root);return doc
    if typ!='resolucion':return doc
    if outside_scope(info['ministerio_publicador'],title):
        doc['tipo']='fuera_ambito';return doc
    for i,t in enumerate(root.findall('.//texto//table'),1):
        m=table_mapping(t)
        if m is None:doc['avisos'].append(f'Tabla {i}: estructura no reconocida');continue
        doc['tablas_reconocidas']+=1
        width=len(t.findall('./thead/tr')[1])
        for j,tr in enumerate(t.findall('./tbody/tr'),1):
            vals=xml_row(tr,width,m)
            if vals is None:
                doc['avisos'].append(f'Tabla {i} fila {j}: celdas combinadas o longitud incompatible');continue
            row=make_row(vals,m,info,i,j)
            if row:doc['filas'].append(row)
            else:doc['avisos'].append(f'Tabla {i} fila {j}: no identificada')
    if not doc['filas']:doc['avisos'].append('Sin filas XML compatibles; anexo PDF u otro formato pendiente')
    return doc
def obtain(id,data,force=False):
    if not ID.fullmatch(id):raise ValueError('ID inválido')
    p=data/'documentos'/f'{id}.json'
    if p.exists() and not force and load(p,{}).get('version',1)>=VERSION:return load(p,{})
    doc=parse(fetch(f'{BASE}/diario_boe/xml.php?id={id}'),id)
    if doc['tipo']=='resolucion' and not doc['filas'] and doc['url_pdf'].startswith(BASE+'/boe/dias/'):
        try:
            rows,notes=pdf_rows(fetch(doc['url_pdf']),doc)
            if rows:
                doc['filas']=rows
                doc['avisos']=['Extracción PDF; formatos no reconocidos aparte']+notes
            else:doc['avisos']+=notes
        except Exception as e:doc['avisos'].append('PDF no procesado: '+type(e).__name__)
    atomic(p,doc)
    print(f'{id}: {len(doc["filas"])} filas, {len(doc["avisos"])} avisos',flush=True)
    return doc
def collect(day,data,refresh=False):
    raw=fetch(f'{BASE}/datosabiertos/api/boe/sumario/{day.replace("-","")}',missing=True)
    if raw is None:return {'estado':'sin_sumario_404','documentos':0}
    c=candidates(raw)
    for id in c:obtain(id,data,refresh);time.sleep(.12)
    return {'estado':'ok','documentos':len(c)}
def write_csv(path,fields,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter=';',extrasaction='ignore');w.writeheader()
        for row in rows:
            w.writerow({k:("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@')) else v) for k,v in row.items()})
def check_changes(docs):
    affected={}
    by_id={d['boe_id']:d for d in docs}
    for d in docs:
        if d['tipo']=='resolucion':
            for ref in d['posteriores']:
                if re.search(r'CORRIG|CORREC|MODIFIC|ANUL|REVOCA|DEJA SIN EFECTO',norm(ref['texto'])):
                    affected.setdefault(d['boe_id'],{})[ref['id']]=by_id.get(ref['id'],{}).get('ordenes_afectados',[])
        if d['tipo']=='cambio':
            for ref in d['anteriores']:
                if by_id.get(ref['id'],{}).get('tipo')=='resolucion':
                    affected.setdefault(ref['id'],{})[d['boe_id']]=d['ordenes_afectados']
    return affected
def export(data,out):
    docs=[load(p,{}) for p in sorted((data/'documentos').glob('BOE-A-*.json'))];affected=check_changes(docs)
    out.mkdir(parents=True,exist_ok=True)
    rows=[]
    for d in docs:
        changes=affected.get(d['boe_id'],{})
        for original in d['filas']:
            r=dict(original);order=r['orden'].split('/')[-1].strip()
            flags=[id for id,orders in changes.items() if not orders or order in orders]
            r['control_correcciones']='Pendiente: '+', '.join(flags) if flags else 'Sin cambio detectado para esta fila'
            r['uso_estadistico']='Sí' if not flags and r['clasificacion']=='Cuerpo objetivo' and r['estado_publicado']=='Adjudicada' else 'No'
            rows.append(r)
    target=[r for r in rows if r['uso_estadistico']=='Sí']
    write_csv(out/'adjudicaciones_c1_c2.csv',FIELDS,target)
    write_csv(out/'historico_resultados_sin_identidad.csv',FIELDS,rows)
    write_csv(out/'documentos_adjudicacion.csv',['boe_id','fecha_publicacion','ministerio_publicador','titulo','tipo','convocatoria_boe','url_fuente','tablas_reconocidas','filas','avisos','ordenes_afectados'],
      [dict(d,filas=len(d['filas']),avisos=' | '.join(d['avisos']),ordenes_afectados=' | '.join(d['ordenes_afectados'])) for d in docs])
    stats=Counter((r['cuerpo_objetivo'],r['relacion_puestos']) for r in target)
    write_csv(out/'resumen_cuerpos.csv',['cuerpo','relacion','adjudicaciones'],[dict(cuerpo=k[0],relacion=k[1],adjudicaciones=v) for k,v in sorted(stats.items())])
    state=load(data/'estado.json',{})
    write_csv(out/'cobertura_dias.csv',['fecha','estado','documentos'],[dict(v,fecha=k) for k,v in sorted(state.items())])
    summary={'documentos':len(docs),'filas_publicadas_extraidas':len(rows),'adjudicaciones_objetivo_en_estadistica':len(target),
    'por_cuerpo':dict(Counter(r['cuerpo_objetivo'] for r in target)),'mismo_rpt':sum(r['relacion_puestos']=='Mismo RPT' for r in target),
    'rpt_distinto':sum(r['relacion_puestos']=='RPT distinto' for r in target),'rpt_no_comparable':sum(r['relacion_puestos']=='RPT no comparable' for r in target),
    'filas_bloqueadas_por_cambio':sum(r['control_correcciones'].startswith('Pendiente') for r in rows),
    'documentos_con_avisos':sum(bool(d['avisos']) for d in docs),'fuera_ambito':sum(d['tipo']=='fuera_ambito' for d in docs),'documentos_version_antigua':sum(d.get('version',1)<VERSION for d in docs),'dias':dict(Counter(v['estado'] for v in state.values()))}
    atomic(out/'resumen_adjudicaciones.json',summary);print(json.dumps(summary,ensure_ascii=False),flush=True)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--desde',default='2020-01-01');p.add_argument('--hasta');p.add_argument('--lote',type=int,default=60)
    p.add_argument('--limite-minutos',type=int,default=35);p.add_argument('--recientes',type=int,default=7);p.add_argument('--documento',action='append',default=[])
    p.add_argument('--reprocesar-lote',type=int,default=80);p.add_argument('--solo-exportar',action='store_true');p.add_argument('--data',type=Path,default=ROOT/'data_adjudicaciones')
    p.add_argument('--out',type=Path,default=ROOT/'salida_adjudicaciones');a=p.parse_args()
    today=dt.datetime.now(ZoneInfo('Europe/Madrid')).date()
    data=a.data;data.mkdir(parents=True,exist_ok=True)
    status=load(data/'estado.json',{})
    deadline=time.monotonic()+60*a.limite_minutos
    try:
        if a.documento:
            for id in a.documento:obtain(id,data,True)
        elif not a.solo_exportar:
            old=[x for x in sorted((data/'documentos').glob('BOE-A-*.json')) if load(x,{}).get('version',1)<VERSION]
            for f in old[:a.reprocesar_lote]:
                if time.monotonic()>deadline:break
                try:obtain(f.stem,data,True)
                except Exception as e:print(f'Reproceso pendiente {f.stem}: {type(e).__name__}',flush=True)
            start=dt.date.fromisoformat(a.desde);end=min(dt.date.fromisoformat(a.hasta) if a.hasta else today-dt.timedelta(days=1),today-dt.timedelta(days=1))
            if start>end or a.lote<0 or a.recientes<0:p.error('Fechas/lote incorrectos')
            days=[(start+dt.timedelta(days=i)).isoformat() for i in range((end-start).days+1)]
            recent=days[-a.recientes:] if a.recientes else []
            done=('ok','sin_sumario_404')
            pending=[d for d in days if status.get(d,{}).get('estado') not in done and d not in recent]
            for day in list(dict.fromkeys(recent+pending[:a.lote])):
                if time.monotonic()>deadline:print('Límite de tiempo; continuará desde el estado guardado',flush=True);break
                try:status[day]=collect(day,data,day in recent)
                except Exception as e:status[day]={'estado':'error','detalle':type(e).__name__};print(f'{day}: ERROR {type(e).__name__}',flush=True)
                atomic(data/'estado.json',status)
        if not a.solo_exportar:
            # Recuperar automáticamente correcciones referenciadas aunque sean posteriores al tramo escaneado.
            for f in sorted((data/'documentos').glob('BOE-A-*.json')):
                if time.monotonic()>deadline:break
                doc=load(f,{})
                for ref in doc.get('posteriores',[]):
                    if re.search(r'CORRIG|CORREC|MODIFIC|ANUL|REVOCA|DEJA SIN EFECTO',norm(ref['texto'])) and not (data/'documentos'/f'{ref["id"]}.json').exists():
                        try:obtain(ref['id'],data)
                        except Exception as e:print(f'Corrección pendiente {ref["id"]}: {type(e).__name__}',flush=True)
    finally:export(data,a.out)
if __name__=='__main__':main()
