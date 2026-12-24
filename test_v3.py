import unittest,os,time
from unittest.mock import patch
import collect,feedback,bot,discovery,app,ranking,provenance
class V3(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ,{'DATABASE':':memory:'}):self.c=collect.db()
        self.addCleanup(self.c.close)
        self.c.execute("insert into items(id,url,title,source,kind,body,priority,state,seen,topic) values(1,'https://example.org/one','Frontier models independently reproduce a result','lab','lab','',12,'pending',unixepoch(),'Models')")
    def test_private(self):
        self.assertIn('/track_1',feedback.answer(self.c,'/start feedback_1',1))
        with patch.object(feedback,'answer') as answer:
            bot.handle(self.c,{'chat':{'type':'group','id':1},'from':{'id':1},'text':'/track_1'},'')
            answer.assert_not_called()
    def test_import_once(self):
        import vercel.blob.sync as b
        from types import SimpleNamespace
        feedback.schema(self.c)
        with patch.object(b,'put_blob') as put:
            feedback.answer(self.c,'/investigate 1',12)
            self.assertEqual(put.call_args.kwargs['access'],'private')
        with patch.object(b,'query_blobs',return_value=[SimpleNamespace(pathname='votes/12.json')]),patch.object(b,'get_blob',return_value=SimpleNamespace(body=put.call_args.args[1])):
            feedback.ingest(self.c)
            self.c.execute('delete from inbox_sync')
            feedback.ingest(self.c)
        self.assertEqual(self.c.execute('select count(*) from reactions').fetchone()[0],1)
        self.assertEqual(self.c.execute('select priority from items').fetchone()[0],18)
    def test_different_result(self):
        claim=dict(subject='Model 3',test='Trial A',protocol='fixed cost',result='90%')
        a=dict(source='lab',url='https://openai.com/test',kind='lab',label='company-reported',quote='Model 3 scored 90% on Trial A at fixed cost')
        b=dict(source='test',url='https://metr.org/test',kind='evaluator',label='independently verified',quote='We tested Model 3 at fixed cost on Trial A and measured 90%')
        self.assertTrue(provenance.matched([a,b],claim))
        for token in ('Model 3','fixed cost','Trial A','90%'):
            self.assertFalse(provenance.matched([a,dict(b,quote=b['quote'].replace(token,'something else'))],claim))
        self.assertFalse(provenance.matched([a,dict(b,quote=b['quote']+' according to the vendor')],claim))
    def test_search(self):
        with patch.object(discovery,'find',return_value=[('https://example.org/abc','AI models independently reproduce results','',time.time())]):
            self.assertEqual(discovery.discover(self.c),1)
            self.assertEqual(discovery.discover(self.c),0)
        self.assertEqual(self.c.execute('select kind from items where id=2').fetchone()[0],'discussion')
    def test_parallel(self):
        self.assertEqual(ranking.rank(self.c),1)
        self.assertEqual(ranking.rank(self.c),0)
        self.assertEqual(self.c.execute('select count(*) from comparisons').fetchone()[0],1)
        self.assertEqual(self.c.execute('select state from items').fetchone()[0],'review')
        self.assertNotIn('Frontier models independently',app.render(self.c,{},public=True))
