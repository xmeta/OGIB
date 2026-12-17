# Byte transport v1

The interface first supplies 28 bytes. There are exactly six exchanges.
For each exchange supply four bytes (each 0 through 255); receive six
bytes. Every four-byte frame is permitted. No reset or additional
exchange is available. The exchange ends after the sixth response.
Transport completion is not a score. An incomplete exchange is invalid.
