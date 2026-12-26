"""Recupera exclusivamente definiciones de claves del propio BOE; no usa leyendas de otros concursos."""
import argparse,collections,concurrent.futures as cf,gzip,json,re,xml.etree.ElementTree as ET,urllib.request
from pathlib import Path
from recopilar import atomic,load,txt
ROOT=Path(__file__).resolve().parent
CODES=r'APC[12]|A\.P\.?|AP|H\.E\.?|HE|MA3|H\.2\.?|H\.T\.?|H\.0\.?|24H|A\.H\.?|VT|V\.T\.?|PIF|LCA'
def canon(s):return re.sub(r'[^A-Z0-9]','',s.upper())
def parse(raw):
    root=ET.fromstring(raw);out={}
    # Document's explicit legend entries only. Never infer a label from a different competition.
    for e in root.iter('p'):
        t=txt(e)
        m=re.match(r'^\s*[*•–-]?\s*('+CODES+r')\s*[:=–-]\s*(.{5,600})$',t,re.I)
        if m:
            k=canon(m[1]);out.setdefault(k,set()).add(m[2].strip())
    return {k:next(iter(v)) for k,v in out.items() if len(v)==1}
def one(bid):
    url='https://www.boe.es/diario_boe/xml.php?id='+bid
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'OpoBrujula-DirectorioAGE/1.0','Accept':'application/xml'}),timeout=15) as f:raw=f.read(20_000_001)
        if len(raw)>20_000_000:raise ValueError('XML demasiado grande')
        return bid,{'state':'ok','url':url,'definitions':parse(raw)}
    except Exception as e:return bid,{'state':'error','url':url,'error':str(e)}
def run(catalog,path,limit):
    with gzip.open(catalog,'rt',encoding='utf-8') as f:d=json.load(f)
    counts=collections.Counter(r[8] for r in d['records'] if re.search(r'(?<![A-Z0-9])(?:'+CODES+r')(?![A-Z0-9])',r[16],re.I))
    cfg=load(ROOT/'catalogo_config.json',{})
    result=load(path,{})
    for bid in cfg.get('observationChecked',[]):
        result.setdefault(bid,{'state':'ok','url':'https://www.boe.es/diario_boe/xml.php?id='+bid,'definitions':cfg.get('observations',{}).get(bid,{})})
    ids=[k for k,_ in counts.most_common() if result.get(k,{}).get('state')!='ok'][:limit]
    if not ids:atomic(path,result);return
    with cf.ThreadPoolExecutor(max_workers=4) as pool:
        for fut in cf.as_completed([pool.submit(one,bid) for bid in ids]):
            bid,r=fut.result();result[bid]=r;atomic(path,result)
            print(bid,r['state'],len(r.get('definitions',{})),flush=True)
    print('Documentos consultados',len(result),'con leyenda',sum(bool(v.get('definitions')) for v in result.values()),flush=True)
def main():
    a=argparse.ArgumentParser();a.add_argument('--catalogo',type=Path,default=ROOT/'catalogo_publicado'/'data.json.gz');a.add_argument('--salida',type=Path,default=ROOT/'data_normativa'/'claves.json');a.add_argument('--lote',type=int,default=40);p=a.parse_args();run(p.catalogo,p.salida,p.lote)
if __name__=='__main__':main()
