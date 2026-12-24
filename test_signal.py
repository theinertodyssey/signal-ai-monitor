import unittest,os
from unittest.mock import patch
import app,analyst as a,collect as f

class Test(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{'DATABASE':':memory:','TELEGRAM_TOKEN':'test','TELEGRAM_CHAT_ID':'123'})
        env.start()
        self.addCleanup(env.stop)
        self.c=f.db()
        self.addCleanup(self.c.close)
        self.now=int(f.time.time())
        self.quote='Model 3 achieved 90% on Trial A under protocol B.'
        self.docs={1:dict(kind='lab',source='A',url='https://openai.com/one',text=self.quote),2:dict(kind='evaluator',source='B',url='https://metr.org/two',text=self.quote)}
        self.docs[2]['text']='We tested Model 3 on Trial A under protocol B and measured 90%.'
        self.result={**dict.fromkeys(a.fields,'test'),'decision':'include','why':'evidence','what':self.quote,'claim':dict(subject='Model 3',test='Trial A',protocol='protocol B',result='90%'),'impact':5,'class':'breakthrough','evidence':[[1,self.quote,'company-reported'],[2,self.docs[2]['text'],'independently verified']]}
        for i,d in self.docs.items():
            self.c.execute("insert into items(id,title,source,kind,url,body,seen,state,priority,topic,reason) values(?,?,?,?,?,?,?,'review',5,'Safety','test')",(i,'Example reliability trial <script>',d['source'],d['kind'],d['url'],d['text'],self.now-90000))
        self.c.commit()
    def test_feeds(self):
        for b in [b'<rss><item><title>Hello</title><link>https://abc.test/a?utm_id=2</link></item></rss>',b'<feed><entry><title>Hello</title><link href="https://abc.test/a"/></entry></feed>']:
            self.assertEqual(list(f.parse('',b))[0][:2],('https://abc.test/a','Hello'))
        self.assertTrue(list(f.parse('https://example.com',b'<html><a href="/blog/topic-test">Testing January 1, 2025</a></html>'))[0][3])
    def test_alert_duplicate_and_escape(self):
        with patch.object(a,'fetch',return_value=b'<html></html>'),patch.object(a,'ask',side_effect=[self.result,{'publish':True,'reason':'verified consequence'},self.result]):
            a.review(self.c)
            a.review(self.c)
        self.assertEqual([r[0] for r in self.c.execute('select state from items order by id')],['included','duplicate'])
        self.assertEqual(self.c.execute('select count(*) from outbox').fetchone()[0],1)
        self.assertNotIn('<script>',app.render(self.c,{'view':['Archive']}))
        self.assertIn('protocol B',app.render(self.c,{}))
    def test_hype(self):
        self.result['evidence'].pop()
        self.assertEqual(a.gate(self.c,{'id':1},self.result,self.docs)[0],'held')
        self.result['class']='incremental'
        self.docs[1]['kind']='discussion'
        self.assertEqual(a.gate(self.c,{'id':1},self.result,self.docs)[0],'held')
    def test_fake_quote(self):
        self.docs[1]['text']='other'
        self.assertEqual(a.gate(self.c,{'id':1},self.result,self.docs)[0],'held')
    def test_repetition_is_not_corroboration(self):
        self.docs[2]['text']=self.quote
        self.result['evidence'][1][1]=self.quote
        self.assertEqual(a.gate(self.c,{'id':1},self.result,self.docs)[0],'held')
    def test_reports(self):
        for n,k,u in f.sources():self.c.execute("insert into health values(?,?,?,?,?)",(n,self.now,self.now,1,''))
        with patch.object(a,'enabled',return_value=True):
            a.report(self.c,'backlog',self.now,False)
            self.assertNotIn(a.QUIET,self.c.execute('select body from reports').fetchone()[0])
            self.c.execute("delete from reports where id='backlog'")
            self.c.execute("update items set state='excluded'")
            a.report(self.c,'daily',self.now,False)
            a.report(self.c,'daily',self.now,False)
            self.assertIn(a.QUIET,self.c.execute('select body from reports').fetchone()[0])
            self.assertEqual(self.c.execute('select count(*) from reports').fetchone()[0],1)
            self.c.execute("update health set error='down'")
            a.report(self.c,'partial',self.now,False)
            self.assertNotIn(a.QUIET,self.c.execute("select body from reports where id='partial'").fetchone()[0])
    def test_delivery(self):
        a.queue(self.c,'test')
        with patch.object(a,'fetch',side_effect=TimeoutError()):a.deliver(self.c)
        self.assertEqual(self.c.execute('select tries from outbox').fetchone()[0],1)
        self.c.execute('update outbox set due=0')
        with patch.object(a,'fetch',return_value=b'{"ok":true}'):a.deliver(self.c)
        self.assertIsNone(self.c.execute('select * from outbox').fetchone())
    def test_screen(self):
        self.c.execute("update items set state='pending'")
        with patch.object(a,'ask',return_value={'rows':[[1,False,'routine'],[2,True,'material']]}):a.screen(self.c)
        self.assertEqual(self.c.execute('select state from items where id=1').fetchone()[0],'excluded')
if __name__=='__main__':unittest.main()
