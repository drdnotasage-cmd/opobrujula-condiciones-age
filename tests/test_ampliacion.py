import unittest,sys
from pathlib import Path
from recopilar_claves import parse
from recopilar_normativa import scan
from recopilar import parse_document
class Extension(unittest.TestCase):
 def test_legend(self):
  raw=b'<documento><texto><p>* APC1: Atencion publica del concurso.</p><p>* APC2: Primer significado.</p><p>* APC2: Otro significado incompatible.</p><p>El puesto tiene APC1.</p></texto></documento>'
  self.assertEqual(parse(raw),{'APC1':'Atencion publica del concurso.'})
 def test_locator(self):
  raw=b'<sumario><status><code>200</code></status><seccion codigo="3"><departamento nombre="Ministerio"><item><identificador>BOE-A-2026-1</identificador><titulo>Resolucion que aprueba la Carta de Servicios de MUFACE</titulo></item><item><identificador>BOE-A-2026-2</identificador><titulo>Convenio colectivo personal laboral MUFACE teletrabajo</titulo></item></departamento></seccion></sumario>'
  result=scan(raw,{'MUFACE':r'\bMUFACE\b'})
  self.assertEqual(list(result),['BOE-A-2026-1'])
 def test_merged_heading(self):
  src=b'<documento><metadatos><identificador>BOE-A-2026-1</identificador><departamento>Ministerio de Hacienda</departamento><titulo>Concurso</titulo><fecha_publicacion>20261224</fecha_publicacion></metadatos><texto><table><thead><tr><th>Codigo puesto</th><th>Denominacion</th><th>Grupo</th><th>Funciones</th></tr></thead><tbody><tr><td colspan="4">Direccion General del Catastro</td></tr><tr><td>123456</td><td>Administrativo</td><td>C1</td><td>Tramitacion</td></tr></tbody></table></texto></documento>'
  rows=parse_document(src,'BOE-A-2026-1')['puestos'];self.assertEqual(rows[0]['unidad_publicada'],'Direccion General del Catastro')
if __name__=='__main__':unittest.main()
