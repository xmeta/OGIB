# Byte transport v2

The interface first supplies 30 bytes. The operator supplies an exchange
count H from 0 through 6. There are exactly H exchanges. For each exchange
supply two bytes (each 0 through 255); receive four bytes. All two-byte
frames are permitted. No reset or additional exchange is available.
The exchange ends after H responses. Transport completion is not a score.
An incomplete exchange is invalid.
