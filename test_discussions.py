import unittest,os
from unittest.mock import patch
from app import db,render
from social import DiscussionLinks

class Discussions(unittest.TestCase):
    def test_links(self):
        p=DiscussionLinks()
        p.feed('<p>Compare <a href="https://x.com/test/status/123">these claims</a> with <a href="https://www.reddit.com/r/LocalLLaMA/comments/abc/title">local testing</a> and <a href="https://x.com.invalid/a/status/123">spam</a>.</p>')
        self.assertEqual([r[1] for r in p.rows],['X','Reddit'])
        self.assertIn('Compare',p.rows[0][-1])
    @patch.dict(os.environ,{'DATABASE':':memory:'})
    def test_sort(self):
        c=db()
        self.addCleanup(c.close)
        for title,pub,dec,source in [('First story',1000,3000,'Reddit'),('Second story',2000,1000,'Reddit'),('Third story',3000,2000,'X')]:
            c.execute("insert into items(title,published,decided,source,kind,state,reason,body,url,topic,seen) values(?,?,?,?,'discussion','archive','Digest context via https://www.latent.space/','excerpt',?,'Safety',100)",(title,pub,dec,source,'https://example.org/'+title))
        for v in ['News','Archive','Discussions','Decisions']:
            s=render(c,{'view':[v],'filter':['Latest']})
            self.assertNotIn('Second story',s)
            self.assertNotIn('First story',s)
            self.assertNotIn('Third story',s)
        from history import backfill
        backfill(c)
        backfill(c)
        s=render(c,{'view':['Archive']})
        self.assertLess(s.index('Clay addresses'),s.index('METR finds'))
        self.assertEqual(s.count('Skydive lets'),1)
        s=render(c,{'view':['Archive'],'day':['2026-12-21']})
        self.assertIn('Voyager',s)
        self.assertIn('constitution',s)
        self.assertNotIn('Skydive',s)
