import tempfile
import unittest
from unittest.mock import Mock, patch

from main_menu_status import MainMenuStatusService


class MainMenuSocialPauseTests(unittest.TestCase):
    def test_home_status_skips_friend_and_party_reads_but_keeps_wallet(self):
        with tempfile.TemporaryDirectory() as directory:
            account = Mock()
            account.read.return_value = object()
            account.message.return_value = object()
            with patch('game_account.OwnAccount', return_value=account), patch(
                'google.protobuf.json_format.MessageToDict', return_value={'ledgers': []}
            ):
                state = MainMenuStatusService(directory).refresh_sync()

            account.read.assert_called_once()
            args = account.read.call_args.args
            self.assertEqual(args[:3], ('ledger', 'LedgerService', 'GetFunds'))
            self.assertEqual(state['online_friends'], [])
            self.assertEqual(state['party'], [])
            account.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
