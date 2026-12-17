# Byte transport v1

The interface first supplies 15 bytes. There are exactly seven exchanges.
For each exchange supply two bytes (each 0 through 255); receive four
bytes. All two-byte frames are permitted. No reset or additional
exchange is available. The exchange ends after the seventh response.
Transport completion is not a score. An incomplete exchange is invalid.
