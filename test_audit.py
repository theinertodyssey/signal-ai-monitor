import unittest,os,time
from unittest.mock import patch
import collect,bot,editorial,app,history,analyst
class Audit(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ,{'DATABASE':':memory:'}):self.c=collect.db()
        self.addCleanup(self.c.close)
        with self.c:history.backfill(self.c)
    def test_origin(self):
        html=app.render(self.c,{'view':['Archive']},public=True)
        self.assertEqual(html.count('Historical review'),12)
        self.assertNotIn('Automated review',html)
    def test_owner_lookup(self):
        self.assertIn('INCLUDED',bot.answer(self.c,'/why Opus',''))
        self.assertIn('No saved',bot.answer(self.c,'/weekly',''))
        self.c.execute("insert into reports values('Daily 1',1,'test report')")
        self.assertEqual(bot.answer(self.c,'/brief',''),'test report')
    def test_partial_screen(self):
        for i in range(64):
            self.c.execute("insert into items(title,body,source,kind,seen,priority,state) values(?,'abstract','lab','lab',?,3,'pending')",(str(i),time.time()))
        with self.assertRaises(ValueError):
            editorial.screen(self.c,lambda *args:{'decisions':{'1':'R','2':'N'}})
        self.assertEqual(self.c.execute("select count(*) from items where state='pending'").fetchone()[0],62)
        self.assertEqual(editorial.screen(self.c,lambda c,p,d:{'decisions':dict.fromkeys(d,'N')}),62)
    def test_undated_baseline(self):
        rows=[('https://example.org/abc','Introducing novel flagship','',0)]
        with patch.object(collect,'sources',return_value=[['sample','lab','https://example.org']]),patch.object(collect,'read_source',return_value=(rows,'')),patch.dict(os.environ,{'VERCEL':'1'}):
            collect.scan(self.c,True)
            collect.scan(self.c,True)
        self.assertEqual(self.c.execute("select count(*) from items where source='sample' and state='pending'").fetchone()[0],0)
    def test_lead_dedup(self):
        for k in ('discussion','discussion','lab'):
            self.c.execute("insert into items(title,kind,state,source) values('An important test of long horizon agent autonomy',?,'pending','Google News')",(k,))
        editorial.consolidate(self.c)
        self.assertEqual(self.c.execute("select count(*) from items where state='duplicate'").fetchone()[0],1)
        self.assertEqual(self.c.execute("select count(*) from items where state='pending'").fetchone()[0],2)
