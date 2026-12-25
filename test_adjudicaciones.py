import unittest, tempfile, pathlib, json, xml.etree.ElementTree as ET
import recopilar_adjudicaciones as a

def sample(headers,groups,rows,boe='BOE-A-2025-1',posterior=''):
    r=ET.Element('documento')
    m=ET.SubElement(r,'metadatos')
    for k,v in [('identificador',boe),('titulo','Resolución por la que se resuelve el concurso general'),('fecha_publicacion','20250101'),('departamento','Ministerio de prueba')]:ET.SubElement(m,k).text=v
    anal=ET.SubElement(r,'analisis');ref=ET.SubElement(anal,'referencias')
    an=ET.SubElement(ET.SubElement(ref,'anteriores'),'anterior',referencia='BOE-A-2024-1');ET.SubElement(an,'palabra').text='PUBLICA'
    if posterior:
        po=ET.SubElement(ET.SubElement(ref,'posteriores'),'posterior',referencia=posterior);ET.SubElement(po,'palabra').text='SE CORRIGEN'
    t=ET.SubElement(ET.SubElement(r,'texto'),'table');h=ET.SubElement(t,'thead')
    tr=ET.SubElement(h,'tr')
    for x,n in groups:ET.SubElement(tr,'th',colspan=str(n)).text=x
    tr=ET.SubElement(h,'tr')
    for x in headers:ET.SubElement(tr,'th').text=x
    b=ET.SubElement(t,'tbody')
    for row in rows:
        tr=ET.SubElement(b,'tr')
        for x in row:ET.SubElement(tr,'td').text=x
    return ET.tostring(r)
class Cases(unittest.TestCase):
    def setUp(self):
        self.headers=['Anexo/Nº','Organismo','Denominación del puesto','Nivel','GR/SB','Localidad/Provincia','Organismo','Denominación del puesto','Niv.','Localidad/Provincia','Apellidos y nombre / NRP','CUE','GR/SB']
        self.groups=[('Puesto adjudicado',6),('Puesto de cese',4),('Datos personales',3)]
        self.row=['I/1','Organismo D','Jefe de negociado (1234567)','18','C1 C2','Madrid','Organismo O','Jefe de negociado (1234567)','16','Madrid','PERSONA FICTICIA 1234','1135','C1']
    def parse(self,rows):return a.parse(sample(self.headers,self.groups,rows),'BOE-A-2025-1')
    def test_exact_body_not_subgroup(self):
        other=self.row.copy();other[-2]='4050';other[-1]='C2'
        r=self.parse([self.row,other])['filas']
        self.assertEqual(r[0]['cuerpo_objetivo'],'C1');self.assertEqual(r[1]['cuerpo_objetivo'],'')
        self.assertNotIn('PERSONA FICTICIA',json.dumps(r))
        self.assertEqual(r[0]['relacion_puestos'],'Mismo RPT')
    def test_desierta(self):
        x=self.row.copy();x[6:]=['','','','','DESIERTA.','','']
        r=self.parse([x])['filas'][0]
        self.assertEqual(r['estado_publicado'],'Desierta / sin adjudicar');self.assertEqual(r['cuerpo_objetivo'],'')
    def test_sepe_nrp_suffix_and_rpt(self):
        h=['N.º orden','N.º RPT','Descripción','Nivel','Localidad - Provincia','Descripción','Nivel','Organismo','Localidad - Provincia','Apellidos y Nombre','NRP']
        g=[('Puesto adjudicado',5),('Puesto de cese',4),('Datos personales',2)]
        r=a.parse(sample(h,g,[['1','2345678','Auxiliar','14','Córdoba','Auxiliar (1234567)','15','Organismo','Madrid','PERSONA FICTICIA','***1234**9 A1146']]),'BOE-A-2025-1')['filas'][0]
        self.assertEqual(r['codigo_rpt_destino'],'2345678');self.assertEqual(r['cuerpo_objetivo'],'C2');self.assertEqual(r['relacion_puestos'],'RPT distinto')
        self.assertNotIn('***1234',json.dumps(r));self.assertNotIn('PERSONA FICTICIA',json.dumps(r))
    def test_technical(self):
        x=self.row.copy();x[2]='Técnico auxiliar de informática (1234567)'
        self.assertEqual(self.parse([x])['filas'][0]['clasificacion'],'Puesto especializado excluido')
    def test_correction_scope(self):
        root=ET.fromstring('<documento><texto><p>Advertidos errores.</p><p>En el puesto n.º orden 156, donde dice X debe decir Y.</p><p>Madrid, 17 de marzo.</p></texto></documento>')
        self.assertEqual(a.correction_scope(root),['156'])
    def test_pending_change_blocks(self):
        d=a.parse(sample(self.headers,self.groups,[self.row],posterior='BOE-A-2025-2'),'BOE-A-2025-1')
        with tempfile.TemporaryDirectory() as t:
            p=pathlib.Path(t);a.atomic(p/'data/documentos/BOE-A-2025-1.json',d);a.export(p/'data',p/'out')
            s=json.loads((p/'out/resumen_adjudicaciones.json').read_text())
            self.assertEqual(s['adjudicaciones_objetivo_en_estadistica'],0)
    def test_cabeceras_antiguas(self):
        h=['N.º ord.','Organismo','Denominación del puesto','Niv.','GR. SBGR.','Localidad Provincia','Organismo','Denominación del puesto','Niv.','Localidad Provincia','Apellidos y nombre','NRP','Cuerpo','GR. SBGR.']
        g=[('Puesto adjudicado',6),('Puesto de cese',4),('Datos personales',4)]
        r=['A/1','Org D','Jefatura de negociado (1234567)','18','C1C2','Madrid','Org O','Auxiliar (1234568)','14','Córdoba','PERSONA FICTICIA','1234','1146','C2']
        d=a.parse(sample(h,g,[r]),'BOE-A-2025-1')
        self.assertEqual(len(d['filas']),1);self.assertEqual(d['filas'][0]['cuerpo_objetivo'],'C2')
    def test_merged_desierta(self):
        raw=sample(self.headers,self.groups,[self.row])
        root=ET.fromstring(raw);tr=root.find('.//tbody/tr')
        for c in list(tr)[6:]:tr.remove(c)
        ET.SubElement(tr,'td',colspan='7').text='DESIERTA.'
        d=a.parse(ET.tostring(root),'BOE-A-2025-1')
        self.assertEqual(d['filas'][0]['estado_publicado'],'Desierta / sin adjudicar')
    def test_outside_scope(self):
        self.assertTrue(a.outside_scope('Comunidad Autónoma de Andalucía','Concurso general'))
        self.assertTrue(a.outside_scope('Ministerio de Justicia','Concurso del Cuerpo de Letrados de la Administración de Justicia'))
    def test_candidates(self):
        raw=b'<response><status><code>200</code></status><data><sumario><seccion codigo="2A"><item><identificador>BOE-A-2025-1</identificador><titulo>Se resuelve el concurso general</titulo></item></seccion><seccion codigo="2B"><item><identificador>BOE-A-2025-2</identificador><titulo>Se convoca el concurso general</titulo></item></seccion></sumario></data></response>'
        self.assertEqual(list(a.candidates(raw)),['BOE-A-2025-1'])
if __name__=='__main__':unittest.main()
