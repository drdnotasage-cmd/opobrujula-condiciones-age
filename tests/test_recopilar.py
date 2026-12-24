import unittest
from recopilar import qualifies,summary_candidates,parse_document,split_info,header_key

class Tests(unittest.TestCase):
    def test_title(self):
        self.assertTrue(qualifies('Resolución por la que se convoca concurso general para la provisión de puestos de trabajo.'))
        self.assertFalse(qualifies('Resolución por la que se resuelve concurso general para la provisión de puestos de trabajo.'))
        self.assertFalse(qualifies('Resolución por la que se convoca oposición para el Cuerpo General Administrativo.'))
    def test_summary(self):
        xml=b'''<response><status><code>200</code></status><data><sumario><diario><seccion codigo="2B"><item><identificador>BOE-A-2026-1</identificador><titulo>Se convoca concurso general para la provision de puestos de trabajo</titulo></item></seccion><seccion codigo="3"><item><identificador>BOE-A-2026-2</identificador><titulo>Se convoca concurso para provision de puestos</titulo></item></seccion></diario></sumario></data></response>'''
        self.assertEqual(list(summary_candidates(xml)),['BOE-A-2026-1'])
    def test_parse(self):
        xml='''<documento><metadatos><identificador>BOE-A-2026-1</identificador><departamento>Ministerio de prueba</departamento><fecha_publicacion>20261224</fecha_publicacion></metadatos><texto><table><caption>Unidad de prueba</caption><thead><tr><th>Código puesto</th><th>Denominación del puesto</th><th>Provincia/Localidad</th><th>GR/SB</th><th>Nv/CD</th><th>CE</th><th>Información relacionada con el puesto de trabajo</th></tr></thead><tbody><tr><td>1234567</td><td>Auxiliar</td><td><p>- CORDOBA</p><p>- POZOBLANCO</p></td><td><p>C1</p><p>C2</p></td><td>16</td><td>4.000,00</td><td>Descripción del puesto de trabajo: Atención al público. Perfil formativo/Cursos de formación: Excel. Méritos específicos: 2 puntos.</td></tr><tr><td>1234568</td><td>Técnico</td><td>Madrid</td><td>A1</td><td>26</td><td>10000</td><td>Funciones: Gestión.</td></tr><tr><td>1234569</td><td>Auxiliar</td><td>Madrid</td><td>C2</td><td>14</td><td>1000</td><td>Descripción del puesto de trabajo: Archivo. Méritos específicos: Experiencia en atención al público.</td></tr></tbody></table></texto></documento>'''
        d=parse_document(xml.encode(),'BOE-A-2026-1')
        self.assertEqual(len(d['puestos']),2)
        r=d['puestos'][0]
        self.assertEqual((r['provincia'],r['localidad']),('CORDOBA','POZOBLANCO'))
        self.assertEqual(r['atencion_publico'],'Mencionada en funciones')
        self.assertEqual(r['subgrupos_admitidos'],'C1 C2')
        self.assertEqual(d['puestos'][1]['atencion_publico'],'No consta')
    def test_headers(self):
        self.assertEqual(header_key('Méritos específicos'),'meritos')
        self.assertEqual(header_key('Complemento específico'),'complemento_especifico_publicado')
    def test_ministerio_universidades(self):
        xml=b'<documento><metadatos><identificador>BOE-A-2020-1</identificador><departamento>Ministerio de Universidades</departamento></metadatos><texto/></documento>'
        self.assertFalse(parse_document(xml,'BOE-A-2020-1')['excluido_ambito'])
    def test_split(self):
        self.assertEqual(split_info('Funciones: Archivo. Méritos específicos: Experiencia.')['funciones'],'Archivo.')
if __name__=='__main__': unittest.main()
