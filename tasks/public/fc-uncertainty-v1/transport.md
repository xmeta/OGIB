# Byte transport v1

The interface first supplies five bytes. The first two positions
list permitted opaque request IDs (zero denotes an unused position).
The third byte Q is the exploration exchange count (1 or 2).
The last two bytes are opaque observation data. There are Q+1
exchanges, each taking three bytes (0 through 255) and returning
two bytes. Every three-byte frame is accepted as transport.
The final exchange permits frames beginning with 149, second byte
1 through 15, third byte 0, 11 or 37. No additional exchange or
reset is available. Transport completion is not a score.
