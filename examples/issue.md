`parse_duration("15m")` returns 15 instead of 900, and `parse_duration("1h30m")` returns 3630
instead of 5400. Minutes seem to be counted as seconds.
