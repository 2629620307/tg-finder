import unittest
from unittest.mock import patch
import supervisor

class SupervisorTests(unittest.TestCase):
    def test_restart_and_backoff(self):
        with patch.object(supervisor.subprocess,'call',side_effect=[1,2,RuntimeError('stop test')]) as run, patch.object(supervisor.time,'sleep') as sleep, patch.object(supervisor,'alert') as alert:
            with self.assertRaisesRegex(RuntimeError,'stop test'):
                supervisor.supervise(['python','bot.py'])
            self.assertEqual(run.call_count,3)
            self.assertEqual([c.args[0] for c in sleep.call_args_list],[5,10])
            self.assertEqual(alert.call_count,1)
    def test_alert_without_configuration(self):
        with patch.dict(supervisor.os.environ,{},clear=True), patch.object(supervisor,'urlopen') as send:
            supervisor.alert('bot',1)
            send.assert_not_called()
