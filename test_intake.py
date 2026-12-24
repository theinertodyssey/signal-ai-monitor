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
    def test_cross_event_recovery(self):
        self.add('Example discovery of a material property')
        self.c.execute("update items set state='excluded',decided=unixepoch(),reason='preprint unrelated to agent behavior event'")
        self.assertEqual(intake.recover(self.c),1)
        self.assertEqual(intake.recover(self.c),0)
        self.assertFalse(intake.crossed('Work unrelated to AI'))
        def fake(c,prompt,data):
            self.assertNotIn('Investigate ONE',prompt)
            self.assertEqual(data['groups'][1]['primary']['id'],1)
            return {'reviews':{'1':{'decision':'exclude','why':'not the first event'}}}
        with patch.object(analyst,'ask',fake),patch.object(investigation,'fetch',return_value=b''):
            with self.assertRaises(ValueError):investigation.batch(self.c)
        self.assertEqual(self.c.execute('select state from items').fetchone()[0],'review')
    def test_article_results(self):
        result='We measured a 65% reduction in interruptions across all evaluated tasks.'
        caveat='However, the study did not cover long-running deployments.'
        s=passages.evidence('A summary.','Background material and introductory discussion. '*40+result+' '+caveat)
        self.assertIn(result,passages.spans(s))
        self.assertIn(caveat,passages.spans(s))
    def test_replication(self):
        self.assertTrue(intake.replication_only('Lab report without independent verification'))
        self.assertFalse(intake.replication_only('Small gain on one benchmark without independent replication'))
    def test_contract(self):
        import formats
        for name in ('reviews','checks','decisions'):
            schema=formats.contract(name,[4,7])['json_schema']['schema']
            self.assertEqual(schema['properties'][name]['required'],['4','7'])
            self.assertFalse(schema['properties'][name]['additionalProperties'])
        item={'decision':'include','evidence':[dict(record_id=7,passage_number=1,label='preliminary')]}
        with self.assertRaises(ValueError):passages.resolve(item,{4:['other group']})
        passages.resolve(item,{7:['Exact evidence']})
        self.assertEqual(item['evidence'],[[7,'Exact evidence','preliminary']])
    def test_short_decision(self):
        import formats
        short,long=formats.contract('reviews',[1])['json_schema']['schema']['$defs']['decision']['anyOf']
        self.assertEqual(short['required'],['decision','why'])
        self.assertNotIn('include',short['properties']['decision']['enum'])
        self.assertEqual(long['properties']['decision']['enum'],['include'])
        self.assertIn('evidence',long['required'])
