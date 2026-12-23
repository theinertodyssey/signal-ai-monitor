import unittest,tempfile,os
from unittest.mock import patch
import pairing_web as p
class Pair(unittest.TestCase):
 def test_auto(self):
    with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'XDG_CONFIG_HOME':d}):
        p.pending.update(code='secret',name='bot',token='dummy',until=p.time.monotonic()+300)
        def msg(text,kind='private'):
            return {'message':{'chat':{'id':7,'type':kind},'from':{'id':7},'text':text}}
        self.assertIn('plain Start',p.verify('secret','dummy',[msg('/start'),msg('/start secret','group')]))
        self.assertTrue(p.pending)
        with patch.object(p,'api',return_value=[msg('/start secret')]):p.watch('secret')
        self.assertFalse(p.pending)
        self.assertEqual(os.environ['TELEGRAM_CHAT_ID'],'7')
        self.assertEqual(os.stat(d+'/signal-private/telegram.json').st_mode&0o777,0o600)
