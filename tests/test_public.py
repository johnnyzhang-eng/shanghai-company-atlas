"""Publication invariants for the frozen example and local review package."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from jobhunter.__main__ import snapshot, export
from scripts.build_site import render
from scripts.fetch_gleif import valid_lei

ROOT=Path(__file__).resolve().parents[1]


class PublicRelease(unittest.TestCase):
    def test_atlas_accounts_for_both_unmatched_directions(self):
        d=json.loads((ROOT/'data/flow.json').read_text(encoding='utf-8'))
        cells=d['cells']
        self.assertTrue(all(set(c)=={'n','r','t','h'} and len(c['r'])==6
                            and len(c['t'])==8 and set(c['t'])<={0,1}
                            and c['n']>0 and bool(c['h'])==bool(sum(c['r'])) for c in cells))
        self.assertEqual(sum(c['n'] for c in cells),215568)
        self.assertEqual(sum(c['n']*sum(c['r']) for c in cells),492944)
        self.assertEqual(sum(c['n'] for c in cells if not c['h']),30034)
        self.assertEqual(sum(c['n'] for c in cells if c['h']>1),78430)
        self.assertEqual(sum(c['n'] for c in cells if sum(c['r'])>1),104791)
        self.assertEqual(d['outside'],[0,0,297043,0,0,0])
        self.assertEqual(sum(x['n'] for x in d['outsideDetail']),297043)
        self.assertEqual(len({x['sourceUrl'] for x in d['outsideDetail']}),16)
        self.assertEqual([sum(c['n']*c['t'][i] for c in cells) for i in range(8)],
                         [3875,5013,169,17151,5393,118,205,80])
        self.assertEqual(sum(c['n'] for c in cells if c['t'][3] and c['t'][4]),1643)
        self.assertEqual(sum(c['n'] for c in cells if c['t'][0] and c['t'][1]),125)

    def test_open_data_minimization(self):
        data=json.loads((ROOT/'data/shanghai.json').read_text(encoding='utf-8'))
        self.assertEqual(data['license'],'CC0-1.0')
        self.assertEqual(len({r['id'] for r in data['rows']}),len(data['rows']))
        self.assertTrue(all(set(r)=={'name','id','district','en','hq','status'} and valid_lei(r['id'])
                            for r in data['rows']))

    def test_site_rebuild(self):
        self.assertEqual(render().encode(),(ROOT/'docs/index.html').read_bytes())

    def test_export_roundtrip(self):
        data=snapshot(ROOT/'examples')
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)/'one'
            export(data,ROOT/'examples',folder)
            self.assertEqual(json.loads((folder/'review.json').read_text(encoding='utf-8')),data)
            with self.assertRaises(FileExistsError):
                export(data,ROOT/'examples',folder)
            db=sqlite3.connect(folder/'atlas.sqlite3')
            try:
                self.assertEqual(db.execute('pragma integrity_check').fetchone(),('ok',))
                self.assertEqual(db.execute('pragma foreign_key_check').fetchall(),[])
                self.assertEqual(db.execute('select count(*) from review where title is null').fetchone(),(2,))
                self.assertEqual(db.execute('select count(*) from evidence where company_id is null').fetchone(),(2,))
                self.assertEqual(dict(db.execute('select status,count(*) from jobs group by status')),
                                 {'pass':1,'review':2,'fail':2})
            finally:
                db.close()
