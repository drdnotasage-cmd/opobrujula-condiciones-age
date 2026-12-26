#!/usr/bin/env python3
"""OpoBrújula: histórico de convocatorias de provisión del BOE (solo AGE, fase 1)."""
import argparse
import csv
import datetime as dt
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
BASE = 'https://www.boe.es'
START = '2020-01-01'
VERSION_EXTRACTOR = 4
FIELDS = ['boe_id','fecha_publicacion','ministerio_publicador','unidad_publicada','orden','plazas',
          'codigo_rpt','denominacion','provincia','localidad','ubicacion_original','nivel',
          'complemento_especifico_publicado','subgrupos_admitidos','administracion','cuerpos_clave',
          'titulacion','formacion_requerida','observaciones','funciones','perfil_formativo','meritos',
          'atencion_publico','evidencia_atencion','informacion_original','url_fuente','alcance','metodo_extraccion','pagina_pdf']
def clean(v):
    return ' '.join((v or '').split())
def norm(v):
    return ''.join(c for c in unicodedata.normalize('NFKD',clean(v).lower()) if not unicodedata.combining(c))
def txt(e):
    if e is None: return ''
    return clean(' '.join(t.strip() for t in e.itertext() if t.strip()))
def node(e,k): return txt(e.find(k))
def atomic(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    tmp.replace(path)
def load(path,default):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default

def fetch(url, not_found=False):
    for attempt in range(3):
        try:
            req=urllib.request.Request(url,headers={'Accept':'application/xml','User-Agent':'OpoBrujula-DirectorioAGE/1.0'})
            with urllib.request.urlopen(req,timeout=25) as res: return res.read()
        except urllib.error.HTTPError as e:
            if e.code==404 and not_found: return None
            if e.code not in (408,429,500,502,503,504): raise
            if attempt==2: raise
        except (urllib.error.URLError,TimeoutError) as e:
            if attempt==2: raise
        time.sleep(2**(attempt+1))
def qualifies(title):
    s=norm(title)
    return bool(re.search(r'\bconcurso\b',s) and re.search(r'\b(convoca|convocan|convocatoria)\b',s)
                and ('provision' in s or 'cubrir' in s) and 'puesto' in s
                and not re.search(r'corrige|correccion|modifica|modificacion|anula|resuelve',s))
def summary_candidates(raw):
    root=ET.fromstring(raw)
    status=root.find('status/code')
    if status is not None and txt(status)!='200': raise ValueError('Sumario no válido: '+txt(status))
    out={}
    for section in root.iter('seccion'):
        if section.get('codigo')!='2B': continue
        for item in section.iter('item'):
            id=node(item,'identificador')
            if re.fullmatch(r'BOE-A-\d{4}-\d+',id) and qualifies(node(item,'titulo')):
                out[id]=node(item,'titulo')
    return out

def header_key(h):
    s=norm(h); compact=re.sub(r'[^a-z0-9]','',s)
    if ('codigo' in s and ('puesto' in s or 'rpt' in s)) or compact in ('codpuesto','codigopto','codpto','codrpt','rpt','codigo'): return 'codigo_rpt'
    if 'denominacion' in s or compact in ('puesto','puestodetrabajo','denompuesto','denomptodetrabajo'): return 'denominacion'
    if 'provincia' in s and 'localidad' in s: return 'ubicacion_original'
    if compact=='provincia': return 'provincia'
    if compact=='localidad': return 'localidad'
    if 'nivel' in s or compact in ('nvcd','ncd','cd','nivcd','nvelcd','nv'): return 'nivel'
    if ('funcion' in s or 'descripcion' in s) and ('merito' in s or 'curso' in s): return 'informacion_original'
    if 'meritos' in s: return 'meritos'
    if 'especifico' in s or compact in ('ce','cespecifico'): return 'complemento_especifico_publicado'
    if 'subgrupo' in s or 'grupo' in s or compact in ('grsb','gr','g','sb','grup','subgpo','subg','subgr','subgrup'): return 'subgrupos_admitidos'
    if 'informacion relacionada' in s or ('funcion' in s and ('merito' in s or 'curso' in s)): return 'informacion_original'
    if 'descripcion' in s or compact in ('funciones','funcionesdelpuesto','tareas','funcionesycometidos','cometidos','principalesfunciones','funcionesprincipales'): return 'funciones'
    if 'cursos de formacion' in s or 'perfil formativo' in s: return 'perfil_formativo'
    if 'orden' in s: return 'orden'
    if 'plaza' in s: return 'plazas'
    if compact in ('adm','administracion'): return 'administracion'
    if 'cuerpo' in s: return 'cuerpos_clave'
    if 'tit' in s: return 'titulacion'
    if 'form' in s: return 'formacion_requerida'
    if 'observ' in compact: return 'observaciones'
    return None

def split_info(s):
    # Se conserva siempre el texto íntegro, incluso si las etiquetas varían.
    pattern=r'(descripci[oó]n\s+(?:del\s+)?puesto(?:\s+de\s+trabajo)?|funciones(?:\s+del\s+puesto)?|perfil\s+formativo(?:\s*/\s*cursos\s+de\s+formaci[oó]n)?|cursos\s+de\s+formaci[oó]n|m[eé]ritos\s+espec[ií]ficos)\s*:'
    matches=list(re.finditer(pattern,s,re.I))
    result={'funciones':'','perfil_formativo':'','meritos':''}
    for i,m in enumerate(matches):
        name=norm(m.group(1))
        key='meritos' if 'meritos' in name else 'perfil_formativo' if 'form' in name else 'funciones'
        value=s[m.end():matches[i+1].start() if i+1<len(matches) else len(s)].strip()
        result[key]=clean(result[key]+' '+value)
    return result

def parse_document(raw,expected_id):
    root=ET.fromstring(raw)
    meta=root.find('metadatos')
    if meta is None or node(meta,'identificador')!=expected_id: raise ValueError('Identificador XML inesperado')
    dept=node(meta,'departamento')
    title=node(meta,'titulo')
    date=node(meta,'fecha_publicacion')
    if re.fullmatch(r'\d{8}',date): date=dt.datetime.strptime(date,'%Y%m%d').date().isoformat()
    # Exclusiones expresas de administraciones ajenas al ámbito funcional.
    outside=bool(re.search(r'^(comunidad autonoma|ayuntamiento|diputacion|universidad\b|cortes generales|tribunal constitucional|consejo general del poder judicial|junta electoral|administracion local)',norm(dept)))
    records=[]; warnings=[]; total_tables=0; recognized=0
    if not outside:
        for i,table in enumerate(root.iter('table'),1):
            total_tables+=1
            header=table.find('thead/tr')
            if header is None:
                header=next((r for r in table.iter('tr') if any(c.tag=='th' for c in r)),None)
            if header is None: continue
            keys=[header_key(txt(c)) for c in header if c.tag in ('th','td')]
            need={'codigo_rpt','denominacion','subgrupos_admitidos'}
            if not need.issubset(keys):
                if 'codigo_rpt' in keys: warnings.append(f'Tabla {i}: cabecera no admitida {keys}')
                continue
            recognized+=1
            if any(c.get('colspan','1')!='1' or c.get('rowspan','1')!='1' for c in header):
                warnings.append(f'Tabla {i}: cabecera combinada');continue
            unit=txt(table.find('caption')); section=''; skipped=0
            for row in table.iter('tr'):
                cells=[c for c in row if c.tag=='td']
                if not cells or row.get('class')=='no_repetir': continue
                if len(cells)==1 and cells[0].get('colspan')==str(len(keys)):
                    heading=txt(cells[0])
                    # Only explicit organisational headings, not legends or annex notes.
                    if len(heading)<250 and re.match(r'^(?:ministerio|secretaria|direccion|subdireccion|delegacion|subdelegacion|gerencia|servicio|unidad|instituto|agencia|jefatura|oficina|centro)\b',norm(heading)) and not re.search(r'\b(?:meritos|requisitos|observaciones|excluidos|convocatoria)\b',norm(heading)):
                        section=heading
                    continue
                if len(cells)!=len(keys) or any(c.get('colspan','1')!='1' or c.get('rowspan','1')!='1' for c in cells):
                    skipped+=1; continue
                vals={k:txt(c) for k,c in zip(keys,cells) if k}
                code=vals.get('codigo_rpt','')
                if not code and vals.get('denominacion') and not vals.get('subgrupos_admitidos') and not vals.get('orden'):
                    section=vals['denominacion'];continue
                if not re.fullmatch(r'\d{4,9}',code):
                    skipped+=1;continue
                if not re.search(r'(?<![A-Z0-9])C[12](?![A-Z0-9])',vals.get('subgrupos_admitidos','').upper()): continue
                loc=vals.get('ubicacion_original','')
                loc_cell=cells[keys.index('ubicacion_original')] if 'ubicacion_original' in keys else None
                if loc_cell is not None:
                    parts=[txt(p).lstrip('-– ').strip() for p in loc_cell.findall('p') if txt(p)]
                    if len(parts)==2: vals['provincia'],vals['localidad']=parts
                info=vals.get('informacion_original','')
                details=split_info(info)
                for key in ('funciones','perfil_formativo','meritos'):
                    if vals.get(key): details[key]=clean(vals[key]+' '+details[key])
                # Las funciones sin etiqueta permanecen en informacion_original, sin atribución automática.
                atend=''
                evidence=''
                for m in re.finditer(r'[^.;\n]*\batenci[oó]n\s+(?:e\s+informaci[oó]n\s+)?(?:al\s+)?(?:p[uú]blico|ciudadan[oa]s?|ciudadan[ií]a)[^.;\n]*',details['funciones'],re.I):
                    snippet=clean(m.group())
                    if re.search(r'\b(sin|no)\b',norm(snippet)): continue
                    atend='Mencionada en funciones';evidence=snippet;break
                rec={k:'' for k in FIELDS};rec.update(vals);rec.update(details)
                rec.update(boe_id=expected_id,fecha_publicacion=date,ministerio_publicador=dept,unidad_publicada=' | '.join(x for x in (unit,section) if x),
                           atencion_publico=atend or 'No consta',evidencia_atencion=evidence,
                           url_fuente=(node(meta,'url_pdf')+'#page='+table.get('pagina_pdf') if table.get('pagina_pdf') else f'{BASE}/diario_boe/txt.php?id={expected_id}'),
                           metodo_extraccion='PDF textual' if table.get('pagina_pdf') else 'XML',pagina_pdf=table.get('pagina_pdf',''),
                           alcance='Subgrupos admitidos; cuerpo y condiciones actuales no confirmados')
                records.append(rec)
            if skipped: warnings.append(f'Tabla {i}: {skipped} filas con formato no reconocido')
    if not recognized and not outside: warnings.append('Sin tablas compatibles: revisar manualmente el PDF/anexo')
    return dict(boe_id=expected_id,titulo=title,fecha_publicacion=date,ministerio=dept,
                url=f'{BASE}/diario_boe/txt.php?id={expected_id}',excluido_ambito=outside,
                tablas=total_tables,tablas_reconocidas=recognized,avisos=warnings,puestos=records,version_extractor=VERSION_EXTRACTOR)

def pdf_to_xml(xml_raw,pdf_raw):
    """Convierte únicamente tablas PDF con encabezados RPT y grupos reconocidos.
    No OCR ni inferencia de celdas. Las páginas no compatibles se enumeran aparte.
    """
    import fitz
    root=ET.fromstring(xml_raw)
    # Construir copia separada para que las tablas originales no se dupliquen.
    synthetic=ET.Element('documento')
    synthetic.append(root.find('metadatos'))
    body=ET.SubElement(synthetic,'texto')
    review=[]
    candidate_count=0
    with fitz.open(stream=pdf_raw,filetype='pdf') as doc:
        for i,page in enumerate(doc):
            # Solo páginas cuyo contenido textual indique una tabla de puestos.
            page_text=norm(page.get_text())
            if not ('puesto' in page_text and ('codigo' in page_text or 'rpt' in page_text) and ('grupo' in page_text or 'gr/sb' in page_text or 'gr/ sb' in page_text)):
                continue
            candidate_count+=1
            dirs=[]
            for b in page.get_text('dict')['blocks']:
                for line in b.get('lines',[]):
                    line_text=' '.join(span['text'] for span in line['spans'])
                    if 'codigo' in norm(line_text) or 'denominacion' in norm(line_text):
                        dirs.append(tuple(round(v) for v in line['dir']))
            rot=270 if dirs.count((0,-1))>dirs.count((0,1)) and dirs.count((0,-1))>dirs.count((1,0)) else 90 if dirs.count((0,1))>dirs.count((1,0)) else 0
            holder=None
            try:
                if rot:
                    holder=fitz.open()
                    rect=page.rect
                    normalized=holder.new_page(width=rect.height,height=rect.width)
                    normalized.show_pdf_page(normalized.rect,doc,i,rotate=rot)
                else: normalized=page
                tables=normalized.find_tables().tables
                matched=False
                for tab in tables:
                    rows=tab.extract()
                    header_at=None
                    for j,row in enumerate(rows[:5]):
                        keys=[header_key(x or '') for x in row]
                        if {'codigo_rpt','denominacion','subgrupos_admitidos'}.issubset(keys) and len([k for k in keys if k])==len(set(k for k in keys if k)):
                            header_at=j;break
                    if header_at is None:continue
                    matched=True
                    header=rows[header_at]
                    table=ET.SubElement(body,'table',{'pagina_pdf':str(i+1)})
                    head=ET.SubElement(ET.SubElement(table,'thead'),'tr')
                    for val in header:ET.SubElement(head,'th').text=val or ''
                    tb=ET.SubElement(table,'tbody')
                    for row in rows[header_at+1:]:
                        # Leyendas y notas fusionadas no son puestos.
                        nonempty=[x for x in row if x and x.strip()]
                        if len(nonempty)<=1 and not (len(row)==len(header) and row[keys.index('denominacion')]):continue
                        if len(row)!=len(header):
                            review.append(f'PDF página {i+1}: fila de tamaño irregular')
                            continue
                        entry=ET.SubElement(tb,'tr')
                        for val in row:
                            cell=ET.SubElement(entry,'td')
                            for line in (val or '').splitlines():ET.SubElement(cell,'p').text=line
                if not matched:review.append(f'PDF página {i+1}: posible anexo sin tabla compatible')
            except Exception as e:
                review.append(f'PDF página {i+1}: error de extracción {e}')
            finally:
                if holder is not None:holder.close()
    if not candidate_count:review.append('PDF sin páginas con encabezado de puesto, código y grupo detectable; puede carecer de código o requerir OCR')
    return ET.tostring(synthetic,encoding='utf-8'),review

def parse_with_pdf(raw,id,pdf_raw=None):
    doc=parse_document(raw,id)
    if doc['excluido_ambito'] or (doc['tablas_reconocidas'] and not doc['avisos']):
        return doc
    meta=ET.fromstring(raw).find('metadatos')
    url=node(meta,'url_pdf')
    if not url.startswith(('https://www.boe.es/','https://boe.es/')):
        doc['avisos'].append('Enlace PDF oficial no disponible')
        return doc
    try:
        extra_xml,review=pdf_to_xml(raw,pdf_raw if pdf_raw is not None else fetch(url))
        extra=parse_document(extra_xml,id)
        # XML tiene prioridad. Evitar duplicados de una misma fila del mismo concurso.
        # Un código RPT debería ser único por concurso; evitar doble fuente incluso con orden faltante.
        seen={r['codigo_rpt'] for r in doc['puestos']}
        added=[]
        for r in extra['puestos']:
            if r['codigo_rpt'] not in seen:
                added.append(r);seen.add(r['codigo_rpt'])
        doc['puestos'].extend(added)
        doc['pdf_tablas_reconocidas']=extra['tablas_reconocidas']
        doc['pdf_puestos_anadidos']=len(added)
        doc['avisos'].extend(review)
        # El aviso de falta de XML deja de ser un error cuando existe extracción PDF,
        # pero la revisión de cobertura se mantiene explícita.
        if extra['tablas_reconocidas']:
            doc['avisos']=[v for v in doc['avisos'] if not v.startswith('Sin tablas compatibles')]
            doc['avisos'].append('Extracción PDF textual: comprobar cobertura y filas frente al anexo original')
        else:
            doc['avisos'].append('PDF sin tablas RPT compatibles: revisión manual')
        doc['avisos'].extend('PDF: '+x for x in extra['avisos'] if not x.startswith('Sin tablas compatibles'))
    except Exception as e:
        doc['avisos'].append(f'PDF pendiente/error: {e}')
        doc['pdf_pendiente']=True
    return doc

def obtain_doc(id,data,force=False):
    if not re.fullmatch(r'BOE-A-\d{4}-\d+',id): raise ValueError('Identificador inválido')
    p=data/'documentos'/f'{id}.json'
    if p.exists() and not force: return load(p,{})
    raw=fetch(f'{BASE}/diario_boe/xml.php?id={id}')
    doc=parse_with_pdf(raw,id)
    # Never discard previously recovered literal evidence on reprocessing.
    if force and p.exists():
        old=load(p,{})
        def identity(r):return (r.get('codigo_rpt'),r.get('orden'),norm(r.get('unidad_publicada')),norm(r.get('denominacion')),norm(r.get('ubicacion_original') or (r.get('provincia','')+' '+r.get('localidad',''))))
        previous=old.get('puestos',[])
        by={identity(r):r for r in doc['puestos']}
        for r in previous:
            k=identity(r)
            if k not in by:doc['puestos'].append(r);by[k]=r
            elif r.get('funciones') and not by[k].get('funciones'):
                # Keep the older literal source and full row; do not combine unrelated cells.
                idx=doc['puestos'].index(by[k]);doc['puestos'][idx]=r;by[k]=r
        if doc.get('pdf_pendiente') and not old.get('pdf_pendiente') and previous:
            doc['avisos'].append('Conservada extracción previa ante error PDF')
    atomic(p,doc)
    print(f'{id}: {len(doc["puestos"])} puestos ({doc.get("pdf_puestos_anadidos",0)} PDF); {len(doc["avisos"])} avisos',flush=True)
    return doc

def reprocess(data,limit):
    paths=sorted((data/'documentos').glob('BOE-A-*.json'))
    logpath=data/'reprocesado_estado.json'
    attempts=load(logpath,{})
    today=dt.date.today()
    candidates=[]
    for p in paths:
        d=load(p,{})
        if d.get('excluido_ambito'):continue
        if not (d.get('pdf_pendiente') or (d.get('version_extractor',1)<VERSION_EXTRACTOR and (not d.get('puestos') or d.get('avisos') or any(not r.get('funciones') for r in d.get('puestos',[]))))):continue
        last=attempts.get(p.stem,'')
        if last and (today-dt.date.fromisoformat(last)).days<7:continue
        # First known partial tables, then unseen documents; failed attempts rotate instead of starving the queue.
        candidates.append((not bool(d.get('puestos')),last,p))
    candidates.sort()
    for _,_,p in candidates[:max(0,limit)]:
        try:obtain_doc(p.stem,data,force=True)
        except Exception as e: print(f'{p.stem}: ERROR al reprocesar, se conserva versión anterior: {e}',file=sys.stderr,flush=True)
        attempts[p.stem]=today.isoformat()
        atomic(logpath,attempts)
    print(f'Reprocesados intentados: {min(len(candidates),max(0,limit))} / {len(candidates)} elegibles (espera 7 días entre reintentos)',flush=True)
def day_range(a,b):
    while a<=b:
        yield a.isoformat();a+=dt.timedelta(days=1)
def collect_day(day,data,status):
    raw=fetch(f'{BASE}/datosabiertos/api/boe/sumario/{day.replace("-","")}',not_found=True)
    if raw is None:
        # El BOE ordinario no se publica normalmente los domingos. En otros días
        # un 404 se conserva pendiente para evitar pérdidas.
        if dt.date.fromisoformat(day).weekday()==6:
            status[day]={'estado':'sin_sumario_404_domingo','documentos':0}
            return
        raise RuntimeError('Sumario 404 en día no domingo; pendiente')
    candidates=summary_candidates(raw)
    for id in candidates:
        obtain_doc(id,data);time.sleep(.15)
    status[day]={'estado':'ok','documentos':len(candidates)}
def export(data,out):
    docs=[load(p,{}) for p in sorted((data/'documentos').glob('BOE-A-*.json'))]
    rows=[r for d in docs for r in d.get('puestos',[])]
    rows.sort(key=lambda r:(r['fecha_publicacion'],r['boe_id'],r['codigo_rpt']))
    out.mkdir(parents=True,exist_ok=True)
    def write(name,fields,rows):
        with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields,delimiter=';',extrasaction='ignore')
            w.writeheader();w.writerows(rows)
    write('puestos_historico.csv',FIELDS,rows)
    # No se fusionan códigos ni se descartan históricos.
    write('documentos.csv',['boe_id','fecha_publicacion','ministerio','titulo','url','tablas','tablas_reconocidas','excluido_ambito','numero_puestos','pdf_tablas_reconocidas','pdf_puestos_anadidos','version_extractor','avisos'],
          [dict(d,numero_puestos=len(d['puestos']),avisos=' | '.join(d['avisos'])) for d in docs])
    write('revision_manual.csv',['boe_id','url','avisos'],[dict(d,avisos=' | '.join(d['avisos'])) for d in docs if d['avisos']])
    status=load(data/'estado.json',{})
    atomic(out/'resumen.json',{'documentos':len(docs),'filas_historicas':len(rows),'codigos_distintos':len(set(r['codigo_rpt'] for r in rows)),
                               'dias_ok':sum(v['estado']=='ok' for v in status.values()),
                               'domingos_sin_sumario':sum(v['estado']=='sin_sumario_404_domingo' for v in status.values()),
                               'dias_error':sum(v['estado']=='error' for v in status.values()),
                               'filas_pdf':sum(r.get('metodo_extraccion')=='PDF textual' for r in rows),
                               'documentos_con_avisos':sum(bool(d['avisos']) for d in docs),
                               'pendientes_reprocesar':sum(d.get('version_extractor',1)<VERSION_EXTRACTOR or bool(d.get('pdf_pendiente')) for d in docs)})
    print(f'Exportación: {len(docs)} documentos, {len(rows)} filas, {len(set(r["codigo_rpt"] for r in rows))} códigos',flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--desde',default=START);p.add_argument('--hasta')
    p.add_argument('--lote',type=int,default=30);p.add_argument('--recientes',type=int,default=7)
    p.add_argument('--documento',action='append',default=[])
    p.add_argument('--reprocesar-lote',type=int,default=60)
    p.add_argument('--solo-reprocesar',action='store_true')
    p.add_argument('--solo-exportar',action='store_true');p.add_argument('--revisar-dia',action='append',default=[])
    p.add_argument('--data',type=Path,default=ROOT/'data');p.add_argument('--out',type=Path,default=ROOT/'salida')
    args=p.parse_args()
    args.data.mkdir(parents=True,exist_ok=True)
    if args.documento:
        for id in args.documento: obtain_doc(id,args.data,force=True)
    elif args.solo_reprocesar:
        reprocess(args.data,args.reprocesar_lote)
    elif not args.solo_exportar:
        reprocess(args.data,args.reprocesar_lote)
        today=dt.datetime.now(ZoneInfo('Europe/Madrid')).date()
        end=min(dt.date.fromisoformat(args.hasta) if args.hasta else today-dt.timedelta(days=1),today-dt.timedelta(days=1))
        start=dt.date.fromisoformat(args.desde)
        if args.lote<0 or args.recientes<0 or start>end: p.error('Fechas/lote incorrectos')
        status=load(args.data/'estado.json',{})
        all_days=list(day_range(start,end))
        recent=[x for x in all_days[-args.recientes:] if status.get(x,{}).get('estado')!='ok'] if args.recientes else []
        pending=[x for x in all_days if status.get(x,{}).get('estado') not in ('ok','sin_sumario_404_domingo') and x not in recent]
        days=list(dict.fromkeys(args.revisar_dia+recent+pending[:args.lote]))
        for day in days:
            try: collect_day(day,args.data,status)
            except Exception as e:
                status[day]={'estado':'error','detalle':str(e)}
                print(f'{day}: ERROR {e}',file=sys.stderr,flush=True)
            atomic(args.data/'estado.json',status)
            time.sleep(.2)
        print(f'Días procesados en esta ejecución: {len(days)}',flush=True)
    export(args.data,args.out)
if __name__=='__main__': main()
