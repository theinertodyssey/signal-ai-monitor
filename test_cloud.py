import unittest,os
from unittest.mock import patch
from collect import db,parse,triage
from history import backfill
import app,bot
class Production(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ,{'DATABASE':':memory:'}):self.c=db()
        self.addCleanup(self.c.close)
        with self.c:backfill(self.c)
    def test_outside_news(self):
        html=b'<html><a href="/claude-opus-5-6-and-sonnet-5-6">Introducing Claude Opus 5.6</a><a href="/pricing">Pricing</a></html>'
        rows=list(parse('https://www.anthropic.com/news',html))
        self.assertEqual(len(rows),1)
        self.assertGreaterEqual(triage(rows[0][1],'','lab')[1],10)
        self.assertGreaterEqual(triage('An AI proof of the BSD rank conjecture','','discussion')[1],10)
    def test_telegram(self):
        with patch.dict(os.environ,{'TELEGRAM_CHAT_ID':'1'}):
            for ident,kind,expected in [(1,'private',True),(2,'private',False),(1,'group',False)]:
                self.assertEqual(bot.authorized({'chat':{'type':kind,'id':ident},'from':{'id':ident}}),expected)
        self.assertIn('rank conjecture',bot.answer(self.c,'/search BSD',''))
        self.assertIn('Opus',bot.answer(self.c,'/day 2026-12-21',''))
        self.assertIn('https://',bot.answer(self.c,'/read 1',''))
    def test_public(self):
        for name in ['Sources','Reports','Archive','News']:
            page=app.render(self.c,{'view':[name]},public=True)
            self.assertNotIn('Telegram',page)
            self.assertNotIn('awaiting review',page)
            self.assertNotIn('view=Sources',page)

class GroqBudget(unittest.TestCase):
    @patch.dict(os.environ,{'DATABASE':':memory:'})
    def test_quota_and_pacing(self):
        import analyst
        from io import BytesIO
        c=db()
        self.addCleanup(c.close)
        with patch.object(analyst,'KEY','dummy'),patch.object(analyst,'ENDPOINT','https://example.test'),patch.object(analyst,'urlopen',side_effect=[BytesIO(b'{"usage":{"total_tokens":112}}'),BytesIO(b'{"usage":{"total_tokens":210}}')]) as send,patch.object(analyst.time,'sleep') as pause:
            analyst.groq_request(c,{})
            analyst.groq_request(c,{})
            self.assertEqual(c.execute('select sum(tokens) from usage_log').fetchone()[0],322)
            self.assertTrue(pause.called)
            c.execute('update usage_log set tokens=95000')
            with self.assertRaises(RuntimeError):analyst.groq_request(c,{})
            self.assertEqual(send.call_count,2)
