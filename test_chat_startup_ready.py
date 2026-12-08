import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import bounty as b
from vision import Frame


class StartupChatTests(unittest.TestCase):
    def test_real_incident_frames_require_no_chat_action(self):
        folder = Path(__file__).resolve().parent / 'runs/liveverify/20261207-191712-690810'
        for filename in ('0001-start.png', '0002-stop.png'):
            with self.subTest(filename=filename):
                frame = Frame(str(folder / filename))
                d = Mock()
                d.screen.return_value = frame
                with patch.object(b, 'leave_battle'), patch.object(b, 'close_board'), patch.object(b, 'set_chat_channels') as settings, patch.object(b, 'chat_clear') as clear:
                    self.assertIs(b.chat_ready(d), frame)
                settings.assert_not_called()
                clear.assert_not_called()
                d.tap.assert_not_called()

    def test_missing_chat_stops_before_settings(self):
        with patch.object(b, 'leave_battle'), patch.object(b, 'close_board'), patch.object(b, 'wait_chat_visible_recover', side_effect=RuntimeError('chat hidden')), patch.object(b, 'set_chat_channels') as settings:
            with self.assertRaisesRegex(RuntimeError, 'chat hidden'):
                b.chat_ready(Mock())
            settings.assert_not_called()

    def test_new_delivery_npc_is_calibrated(self):
        # 首饰店老板（519 / 仙朵拉城）已实机校准：模板、坐标齐备，不再挂在未校准集合里。
        self.assertEqual(b.CHAT_LINKS['npc_shoushi'], '[@N|519|首饰店老板]')
        self.assertEqual(b.NPC_BY_NAME['首饰店老板'], 'npc_shoushi')
        self.assertIn('npc_shoushi', b.CHAT_LINK_SPOTS)
        self.assertIn('npc_shoushi', b.CHAT_LINK_TEMPLATES)
        self.assertNotIn('npc_shoushi', b.CHAT_LINK_UNREADY)
        self.assertTrue((Path(__file__).resolve().parent / 'templates/word/link_npc_shoushi.png').exists())

    def test_chat_spot_refuses_uncalibrated_link(self):
        # 还没有模板/坐标的链接绝不能拿去点：必须报明确的未校准错误，而不是乱点。
        with patch.object(b, 'CHAT_LINK_UNREADY', frozenset({'npc_shoushi'})):
            with self.assertRaisesRegex(RuntimeError, '还没有链接模板'):
                b.chat_spot(Mock(), 'npc_shoushi')

    def test_gear_is_resolved_on_current_frame(self):
        d = Mock(); d.cmd.return_value = b''; frame = d.screen.return_value
        with patch.object(b, 'chat_open', return_value=False), patch.object(b, 'chat_gear_point', return_value=None) as gear:
            with self.assertRaises(RuntimeError):
                b.open_chat_settings(d)
        gear.assert_called_once_with(frame); d.tap.assert_not_called()
