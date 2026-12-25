"""Filtro conservador de perfil para concursos AGE 1135/1146.
No certifica elegibilidad legal. Conserva todos los registros originales.
Uso: python clasificar_puestos.py datos-boe-age.zip --salida salida_clasificada
"""
import argparse, csv, io, json, re, unicodedata, zipfile
from collections import Counter
from pathlib import Path

def normal(x):
    return ' '.join(unicodedata.normalize('NFKD', str(x or '')).encode('ascii','ignore').decode().upper().split())

# Denominaciones, no mera mención a aplicaciones informáticas en las funciones.
PERFILES = [
 ('Informática técnica', r'\b(?:INFORMATICA|INFORMATICOS|INFORMATICAS|ANALISTA (?:DE SISTEMAS|FUNCIONAL|PROGRAMADOR)|PROGRAMADOR|PROGRAMADORA|OPERADOR.*(?:CONSOLA|PERIFERIC|APOYO TECNICO)|ADMINISTRADOR.*(?:SISTEMAS|REDES)|SISTEMAS INFORMATICOS)\b'),
 ('Exámenes y seguridad vial', r'\b(?:EXAMINADOR|EXAMINADORA|INVESTIGADOR.*SEGURIDAD VIAL|COORDINADOR.*EDUCACION VIAL|OPERADOR.*GESTION DE TRAFICO)\b'),
 ('Prevención de riesgos', r'\b(?:AYUDANTE|ESPECIALISTA|TECNICO|TECNICA).*\bPREVENCION\b'),
 ('Laboratorio / investigación', r'\b(?:LABORATORIO|I\s*\+\s*D\s*\+\s*I|ESPECIALISTA OBSERVACION|INVESTIGADOR|INVESTIGADORA)\b'),
 ('Medio ambiente / vigilancia', r'\b(?:AGENTE MEDIOAMBIENTAL|GUARDA MAYOR|GUARDA FORESTAL|VIGILANCIA AEREA)\b'),
 ('Meteorología / aeronáutica', r'\b(?:AERONAUTICO|AERONAUTICA|METEOROLOG|MECANICO.*VUELO|MECANICA.*VUELO|CONTROLADOR AEREO)'),
 ('Inspección técnica', r'\b(?:INSPECTOR|INSPECTORA|SUBINSPECTOR|SUBINSPECTORA|INSPECCION DE TELECOMUNICACIONES|OPERACIONES TOPOGRAFICAS)\b'),
 ('Conducción / oficio técnico', r'^\s*(?:CONDUCTOR|CONDUCTORA|MECANICO|MECANICA|ELECTRICISTA|OPERADOR.*(?:ESPECIALISTA|EXPERTO))\b'),
]
ADMIN = re.compile(r'\b(?:ADMINISTRATIV[OA]|AUXILIAR DE (?:OFICINA|EXTRANJERIA|REGISTRO|ADMINISTRACION)|AYUDANTE DE (?:OFICINA|EXTRANJERIA|ADMINISTRACION|CONTROL INTERNO)|JEFE\s*/?\s*(?:JEFA )?DE (?:NEGOCIADO|SECCION|AREA|EQUIPO)|SUBJEFE|SECRETARIO|SECRETARIA|GESTOR|GESTORA|SUBGESTOR|SUBGESTORA|HABILITADO|HABILITADA|CAJERO|CAJERA|OPERADOR\s*/?\s*(?:OPERADORA )?DE INFORMACION|PUESTO DE TRABAJO)\b')
# Claves generales documentadas, siempre subordinadas a leyenda y bases de cada BOE.
GENERAL={'EX11','EX17','EX18','EX19','EX21','EX23'}
COND={'EX20'}
TARGET={'C1':'1135','C2':'1146'}

def classify(r,g):
    title=normal(r.get('denominacion'))
    groups=set(re.findall(r'\b(?:A1|A2|C1|C2|B)\b',normal(r.get('subgrupos_admitidos'))))
    key=normal(r.get('cuerpos_clave')).replace('EX1 1','EX11')
    explicit=set(re.findall(r'\b\d{4}[A-Z]?\b',key))
    if g not in groups: return 'FUERA_SUBGRUPO','No admite '+g
    if explicit and TARGET[g] not in explicit:
        return 'OTRO_CUERPO','Adscripción explícita a otros cuerpos: '+key
    req=' / '.join(v for v in [normal(r.get('titulacion')),normal(r.get('formacion_requerida'))] if v)
    obs=normal(r.get('observaciones'))
    if req or re.search(r'\b(?:TPB|TPM)\b',obs):
        return 'CONDICION_ESPECIAL','Titulación/formación/observación especial: '+(req or obs)
    for name,p in PERFILES:
        if re.search(p,title):
            return 'PERFIL_ESPECIALIZADO',name
    if key in COND:return 'ACCESO_CONDICIONADO','EX20; destino/cuerpo Seguridad Social, consultar bases'
    if TARGET[g] not in explicit and key not in GENERAL:
        return 'ADSCRIPCION_NO_VERIFICADA','Clave sin validar: '+(key or 'no extraída')
    funcs=normal(r.get('funciones'))
    if re.search(r'\b(?:DESARROLLO DE SOFTWARE|PROGRAMACION EN (?:JAVA|PYTHON|C\+\+)|ADMINISTRACION DE SISTEMAS INFORMATICOS|MANTENIMIENTO DE SERVIDORES|INSTALACION DE SERVIDORES|ANALISIS DE MUESTRAS|CALIFICACION DE PRUEBAS DE APTITUD|EVALUACION DE RIESGOS LABORALES)\b',funcs):
        return 'PERFIL_ESPECIALIZADO','Función técnica expresa en el BOE'
    if re.match(r'^PUESTO DE TRABAJO(?: N\d+)?[ .]*$',title) and not re.search(r'\b(?:TRAMITACION|REGISTRO|ARCHIVO|TAREAS ADMINISTRATIVAS|GESTION ADMINISTRATIVA|ATENCION AL PUBLICO|APOYO ADMINISTRATIVO)\b',funcs):
        return 'PERFIL_NO_VERIFICADO','Título genérico sin función administrativa expresa'
    if not ADMIN.search(title):
        return 'PERFIL_NO_VERIFICADO','Denominación no identificada como administrativa general'
    if not normal(r.get('administracion')):
        return 'ADSCRIPCION_NO_VERIFICADA','Administración no extraída'
    return 'CANDIDATO_GENERAL','Denominación administrativa y adscripción general/expresa; falta validar bases del BOE'

def run(src,out):
    out.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(src) as z, z.open('puestos_historico.csv') as raw:
        reader=csv.DictReader(io.TextIOWrapper(raw,encoding='utf-8-sig'),delimiter=';')
        extra=['clasificacion_C1','motivo_C1','clasificacion_C2','motivo_C2']
        counts={'C1':Counter(),'C2':Counter()}; total=0
        with (out/'historico_clasificado.csv').open('w',encoding='utf-8-sig',newline='') as f, (out/'candidatos_generales.csv').open('w',encoding='utf-8-sig',newline='') as f2:
            writers=[csv.DictWriter(x,fieldnames=reader.fieldnames+extra,delimiter=';') for x in (f,f2)]
            for w in writers:w.writeheader()
            for row in reader:
                total+=1
                for g in TARGET:
                    cat,why=classify(row,g);counts[g][cat]+=1;row['clasificacion_'+g]=cat;row['motivo_'+g]=why
                writers[0].writerow(row)
                if any(row['clasificacion_'+g]=='CANDIDATO_GENERAL' for g in TARGET):writers[1].writerow(row)
        result={'registros_originales':total,'por_subgrupo':{g:dict(c) for g,c in counts.items()},'nota':'Candidatos generales no son elegibilidad certificada. No eliminar histórico. Para cruzar funciones: mismo RPT y territorio o misma denominación y centro verificados; nunca trasladar funciones de otro puesto.'}
        (out/'resumen_filtro.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('zip',type=Path);p.add_argument('--salida',type=Path,default=Path('salida_clasificada'));a=p.parse_args()
    print(json.dumps(run(a.zip,a.salida),ensure_ascii=False,indent=2))
