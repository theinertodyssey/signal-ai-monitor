from unittest import TestCase
from unittest.mock import patch
import collect,analyst,investigation,app,os,time
from provenance import corroborated,owner
class V2(TestCase):
    def setUp(self):
        with patch.dict(os.environ,{'DATABASE':':memory:'}):self.c=collect.db()
        self.addCleanup(self.c.close)
    def test_shared_owner(self):
        self.assertEqual(owner('https://deepmind.google/'),owner('https://ai.google/'))
        self.assertIsNone(owner('https://evilopenai.com/'))
        for url in ('https://arxiv.org','https://alignment.openai.com','https://unknown.org'):
            self.assertFalse(corroborated([dict(kind='evaluator',label='independently verified',quote='We tested the result.',url=url,source='B'),dict(label='company-reported',quote='Vendor report',url='https://openai.com',source='A')]))
    def test_peer(self):
        q='A sufficiently long quote about a single experiment.'
        item=dict(dict.fromkeys(analyst.fields,'trial'),decision='include',impact=5,why='tested',evidence=[[1,q,'peer-reviewed']])
        item['class']='preliminary'
        self.assertEqual(analyst.gate(self.c,{'id':1},item,{1:dict(kind='journal',text=q)})[0],'held')
    def test_batch(self):
        for i in range(1,7):
            self.c.execute("insert into items(id,url,title,source,kind,body,seen,priority,state) values(?,?,?,'sample','lab','abstract',?,?,'review')",(i,'https://example.org/'+str(i),'Trial '+str(i),int(time.time())+i,i))
        def fake(c,p,d):
            self.assertEqual(set(d['groups']),{6,5,4,1})
            return dict(reviews={str(i):dict(decision='exclude',why='routine') for i in d['groups']})
        with patch.object(analyst,'ask',fake):self.assertEqual(investigation.batch(self.c),4)
        self.assertEqual(self.c.execute("select count(*) from items where state='review'").fetchone()[0],2)
    def test_projection(self):
        for view in ('System','Watchlist','Intelligence'):
            self.assertIn(view,app.render(self.c,{'view':[view]},public=True))
    def test_incomplete_and_veto(self):
        q='The organization released a model with new capabilities today.'
        self.c.execute("insert into items(id,url,title,source,kind,body,seen,priority,state) values(1,'https://example.org/test','Model','example','lab',?,unixepoch(),15,'review')",(q,))
        with patch.object(analyst,'ask',return_value={'reviews':{}}):
            with self.assertRaises(ValueError):investigation.batch(self.c)
        self.assertEqual(self.c.execute('select reason from items').fetchone()[0],'Retry incomplete review')
        item=dict(dict.fromkeys(analyst.fields,'test'),decision='include',impact=4,why='specific',evidence=[[1,q,'company-reported']])
        item['class']='announcement'
        with patch.object(analyst,'ask',side_effect=[{'reviews':{'1':item}},{'checks':{'1':{'publish':False,'reason':'Insufficient context'}}}]):
            investigation.batch(self.c)
        self.assertEqual(self.c.execute('select state from items').fetchone()[0],'held')
