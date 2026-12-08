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

    def test_gear_is_resolved_on_current_frame(self):
        d = Mock(); d.cmd.return_value = b''; frame = d.screen.return_value
        with patch.object(b, 'chat_open', return_value=False), patch.object(b, 'chat_gear_point', return_value=None) as gear:
            with self.assertRaises(RuntimeError):
                b.open_chat_settings(d)
        gear.assert_called_once_with(frame); d.tap.assert_not_called()
