import os,time,unittest
from unittest.mock import patch
import collect,editorial,intake,passages,investigation,analyst

class Intake(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ,{'DATABASE':':memory:'}):self.c=collect.db()
        self.addCleanup(self.c.close)
    def add(self,t,k='lab',state='review'):
        self.c.execute("insert into items(title,url,kind,source,body,seen,published,priority,state) values(?,?,?,'lab','',unixepoch(),0,17,?)",(t,'https://openai.com/'+str(len(t)),k,state))
    def test_weak_route(self):
        self.add('What does a Millennium prize mean for AI?', 'discussion')
        self.add('What does a death mean for sociology?', 'journal','excluded')
        editorial.route(self.c,analyst.related)
        self.assertEqual(self.c.execute("select state from items where kind='journal'").fetchone()[0],'excluded')
        self.assertFalse(intake.same_subject('What does a Millennium prize mean for AI?','What does a death mean for sociology?'))
        self.assertTrue(intake.same_subject('Lab reports novel agent coordination in simulations','Evidence of agent coordination in simulations'))
    def test_old(self):
        self.add('Undated')
        with patch.object(collect,'fetch',return_value=b'<html><p>Published Nov 17, 2020</p></html>'):
            intake.maintain(self.c)
        self.assertEqual(self.c.execute('select state from items').fetchone()[0],'archive')
    def test_undated(self):
        self.add('Undated')
        with patch.object(intake,'article_date',return_value=0):intake.maintain(self.c)
        self.assertEqual(self.c.execute('select state from items').fetchone()[0],'held')
        with patch.object(analyst,'ask') as ask:
            self.assertEqual(investigation.batch(self.c,dated=True),0)
            ask.assert_not_called()
    def test_passage(self):
        s='The team documented an unsolicited change in the behavior of its agents.'
        data,table=passages.prepare({1:dict(text=s+' […] '+s)})
        self.assertEqual(data[0]['passages'][1],s)
        for key in (0,3,-1):
            with self.assertRaises(ValueError):passages.resolve(dict(decision='include',evidence=[[1,key,'preliminary']]),table)
        item=dict(decision='include',evidence=[[1,2,'company-reported']])
        passages.resolve(item,table)
        self.assertEqual(item['evidence'][0][1],s)
