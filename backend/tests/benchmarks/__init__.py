"""Performance benchmark tests for Ground Control.

Targets from docs/TESTING.md:
  - Cold startup:      < 2 s
  - Warm startup:      < 1 s
  - Idle RAM:          < 150 MB
  - STT latency:       < 500 ms for 5 s audio  (requires model - @pytest.mark.slow)
  - LLM latency:       < 1 s for short text     (requires LLM - @pytest.mark.slow)
  - SQLite query:      < 10 ms for history page
"""
