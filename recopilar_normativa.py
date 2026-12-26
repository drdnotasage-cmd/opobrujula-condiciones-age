"""Localizador automático de normativa oficial. Los títulos no son condiciones acreditadas."""
import argparse, datetime as dt, json, re, time
from pathlib import Path
from recopilar import fetch, atomic, load, txt, node, norm
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent
def classify(title,department,patterns):
    s=norm(title); t=norm(department)
    if re.search(r'convenio colectivo|personal laboral|contrato de trabajo|personal estatutario|personal docente|fuerzas armadas|guardia civil|policia nacional|universidad',s):return None
    topics=[(r'carta de servicios','Carta de servicios'),(r'teletrabajo|trabajo a distancia','Teletrabajo'),(r'calendario laboral|jornada y horario|jornada de trabajo|horarios de trabajo','Horario'),(r'complemento de productividad|retribuciones del personal funcionario','Retribuciones y productividad'),(r'estructura organica|estatuto del organismo','Organización')]
    # Titles explicitly about a topic, not every reference to an agreement.
    topic=next((v for pattern,v in topics if re.search(pattern,s)),None)
    if not topic:return None
    if re.search(r'comunidad autonoma|ayuntamiento|diputacion|universidad|administracion local',t):return None
    n=re.sub(r'[^A-Z0-9]+',' ',__import__('unicodedata').normalize('NFKD',title).encode('ascii','ignore').decode().upper()).strip()
    hits=[k for k,p in patterns.items() if re.search(p,n)]
    if len(hits)==1:return hits[0],topic
    if not hits and re.search(r'administracion general del estado|personal al servicio del sector publico',s):return 'AGE',topic
    return None
def scan(raw,patterns):
    root=ET.fromstring(raw);status=root.find('status/code')
    if status is not None and txt(status)!='200':raise ValueError('Sumario inválido')
    found={}
    for section in root.iter('seccion'):
        if section.get('codigo') not in ('1','3'):continue
        for dept in section.iter('departamento'):
            for item in dept.iter('item'):
                bid=node(item,'identificador');title=node(item,'titulo')
                if not re.fullmatch(r'BOE-A-\d{4}-\d+',bid):continue
                match=classify(title,dept.get('nombre',''),patterns)
                if match:found[bid]=[match[0],match[1],bid,title,'https://www.boe.es/diario_boe/txt.php?id='+bid]
    return found
def main():
    p=argparse.ArgumentParser();p.add_argument('--lote',type=int,default=60);p.add_argument('--desde',default='2024-01-01');p.add_argument('--repo',type=Path,default=ROOT);a=p.parse_args()
    cfg=load(a.repo/'catalogo_config.json',{});path=a.repo/'data_normativa'/'indice.json';state=load(path,{'days':{},'sources':{}})
    start=dt.date.fromisoformat(a.desde);end=dt.date.today()-dt.timedelta(days=1)
    days=[(start+dt.timedelta(days=i)).isoformat() for i in range((end-start).days+1)]
    pending=[d for d in reversed(days) if state['days'].get(d)!='ok'][:max(0,a.lote)]
    for day in pending:
        try:
            raw=fetch('https://www.boe.es/datosabiertos/api/boe/sumario/'+day.replace('-',''),not_found=True)
            if raw is None and dt.date.fromisoformat(day).weekday()!=6:raise ValueError('Sin sumario')
            if raw:state['sources'].update(scan(raw,cfg['patterns']))
            state['days'][day]='ok'
        except Exception as e: print(day,str(e));state['days'][day]='error'
        atomic(path,state);time.sleep(.2)
    atomic(path,state)
    print('Días cubiertos:',sum(x=='ok' for x in state['days'].values()),'Títulos candidatos:',len(state['sources']))
if __name__=='__main__':main()
