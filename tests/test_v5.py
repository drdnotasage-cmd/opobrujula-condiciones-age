import json,unittest
from pathlib import Path
from collections import defaultdict
class Indicators(unittest.TestCase):
 def setUp(self):
  self.c=json.loads((Path(__file__).resolve().parents[1]/'catalogo_config.json').read_text())
 def test_provinces(self):
  for o,c1,c2,total in [('INSS',5496,2017,10079),('TGSS',4806,2017,9009)]:
   for label,group,target in [('Plantilla efectiva subgrupo C1','C1',c1),('Plantilla efectiva subgrupo C2','C2',c2),('Plantilla efectiva total','',total)]:
    rows=[r for r in self.c['activity'] if r[0]==o and r[1] and r[3]==label]
    self.assertEqual(len({r[1] for r in rows}),52)
    self.assertEqual(sum(r[4] for r in rows),target)
    self.assertTrue(all(r[8]==group and r[7].startswith('https://') for r in rows))
 def test_salary(self):
  for t in self.c['salaryTables'].values():
   for g in ['C1','C2']:
    self.assertAlmostEqual(t['baseMonth'][g]*12+t['baseExtra'][g]*2,t['base'][g],places=2)
