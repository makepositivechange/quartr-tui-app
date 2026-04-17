from unittest.mock import Mock, patch

import main


def test_main_runs_transcript_app() -> None:
    transcript = Mock()

    with patch("main.Transcript", return_value=transcript):
        main.main()

    transcript.run.assert_called_once_with()
