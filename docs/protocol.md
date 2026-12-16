# JEAN Protocol, version 1

This file is the single source of truth. If code and this file disagree, fix one of them.

## Basic rules

- **Part 1** (pairing): browser ↔ server, over WebSocket at `/ws`. Use `wss://` in production.
- **Part 2** (files): browser ↔ browser, over a WebRTC DataChannel.
- **Creator**: shows the QR. **Joiner**: scans it.
- A session holds exactly 2 devices.

Every JSON message has this shape. `payload` is `{}` when there is no data.

```json
{ "v": 1, "type": "MESSAGE_NAME", "payload": {} }
```

## QR link

```
https://<site>/join#s=<sessionId>&t=<joinToken>
```

## Part 1: Pairing

| Type | From → To | Payload | When |
|---|---|---|---|
| `CREATE_SESSION` | Creator → Server | `{}` | First message |
| `SESSION_CREATED` | Server → Creator | `sessionId`, `joinToken`, `expiresIn` (seconds) | Session is ready |
| `JOIN_SESSION` | Joiner → Server | `sessionId`, `joinToken`, `deviceName` | After scanning |
| `JOIN_PENDING` | Server → Joiner | `code` | Waiting for approval |
| `JOIN_REQUEST` | Server → Creator | `requestId`, `deviceName`, `code` | Ask the creator |
| `JOIN_RESPONSE` | Creator → Server | `requestId`, `accepted` (true/false) | Creator decides |
| `JOIN_REJECTED` | Server → Joiner | `{}` | Creator said no |
| `PEER_JOINED` | Server → both | `role` (`creator`/`joiner`), `iceServers` (list) | Creator said yes |
| `OFFER` | Creator → Server → Joiner | `sdp` | After `PEER_JOINED` |
| `ANSWER` | Joiner → Server → Creator | `sdp` | After `OFFER` |
| `ICE_CANDIDATE` | Either → Server → other | `candidate` (object or null) | After `PEER_JOINED` |
| `LEAVE_SESSION` | Either → Server | `{}` | User ends the session |
| `PEER_LEFT` | Server → other | `reason` (`left`/`disconnected`) | Other side is gone |
| `SESSION_EXPIRED` | Server → connected devices | `{}` | Not paired in time |
| `ERROR` | Server → sender | `code`, `message` | Request failed |

### Session states

```
WAITING → PENDING → PAIRED → CLOSED
```

- `WAITING`: created, no joiner yet.
- `PENDING`: joiner is waiting for approval.
- `PAIRED`: creator accepted.
- `CLOSED`: rejected, left, signaling disconnected or expired. Delete it from memory. This does not always end a file transfer (see "Two connections").

### Server rules

- `sessionId` and `joinToken` are long, secure random strings.
- One 120-second deadline starts at creation. It covers `WAITING` and `PENDING` and is never reset. `PAIRED` has no pairing timer.
- The token works once. A second joiner gets `SESSION_FULL`.
- `code` is a random 4-digit number for visual confirmation only, not security. Access needs the `joinToken` and the creator's approval.
- `deviceName` is 1 to 32 characters. Treat it as untrusted text.
- Each WebSocket's session and role are stored on the server.
- Reject messages from the wrong role or in the wrong state.
- Maximum WebSocket message size: 64 KB (65,536 bytes). Oversized messages get `BAD_MESSAGE`.
- Maximum `sdp` length: 50,000 characters.
- Rate limit per connection: 100 messages per 10 seconds. Exceeding it returns `RATE_LIMITED` and closes the socket with code `1008`.
- Limits per IP: maximum 20 concurrent WebSocket connections (excess closed with `1008`), and maximum 10 `CREATE_SESSION` requests per minute (`RATE_LIMITED`).
- Check the `Origin` header before accepting a connection; reject missing or disallowed origins with close code `1008`.
- Never log tokens, SDP or ICE candidates.

### Error codes

| Code | Meaning |
|---|---|
| `BAD_MESSAGE` | Wrong shape or missing field |
| `UNSUPPORTED_VERSION` | `v` is not 1 |
| `SESSION_NOT_FOUND` | Unknown or expired session |
| `INVALID_TOKEN` | Wrong token |
| `SESSION_FULL` | A joiner already exists |
| `NOT_ALLOWED` | Wrong role or state |
| `RATE_LIMITED` | Too many requests |

## Two connections

The WebSocket (browser to server) and WebRTC (browser to browser) live and die separately.

The server does not know if WebRTC is connected. When a WebSocket drops, it closes the session and sends `PEER_LEFT` (`disconnected`) to the other device, if any. Each browser then decides:

| Event | DataChannel not open | DataChannel open |
|---|---|---|
| Own WebSocket drops, or `PEER_LEFT` (`disconnected`) | Pairing fails | Keep transferring |
| `PEER_LEFT` (`left`) | Close | Close |

A user who leaves on purpose also closes their WebRTC connection. If the DataChannel closes, any active transfer fails.

## Part 2: Files

Use an ordered, reliable DataChannel (the default). Control messages are JSON **strings**. File chunks are **binary**.

| Type | From | Payload |
|---|---|---|
| `FILE_OFFER` | Sender | `fileId`, `name`, `size` (bytes), `mimeType` |
| `FILE_ACCEPT` | Receiver | `fileId` |
| `FILE_REJECT` | Receiver | `fileId` |
| `FILE_COMPLETE` | Sender | `fileId` (all chunks sent) |
| `FILE_RECEIVED` | Receiver | `fileId` (saved and size matches) |
| `FILE_CANCEL` | Either | `fileId` |
| `FILE_ERROR` | Either | `fileId`, `message` |

Flow: `FILE_OFFER` → `FILE_ACCEPT` → binary chunks → `FILE_COMPLETE` → `FILE_RECEIVED`

### Transfer rules

- One active transfer per direction. Both directions may run at the same time.
- An outgoing transfer is active from `FILE_OFFER` until `FILE_RECEIVED`, `FILE_REJECT`, `FILE_CANCEL` or `FILE_ERROR`. No new offer before then.
- `fileId` is a random UUID. Chunks have no `fileId`, so they belong to the current accepted file in that direction.
- Send chunks only after `FILE_ACCEPT`.
- If there is no accept or reject in 60 seconds, the sender sends `FILE_CANCEL`.
- Maximum file size: configurable (value to be decided after testing). The sender checks before offering, and the receiver rejects larger offers.
- Maximum queue: 20 files (configurable). The queue stays on the sender's device.
- If saving fails (for example, storage is full), stop, delete partial data where possible, and send `FILE_ERROR`.
- Chunk size is 16 KB.
- Pause when `bufferedAmount` is high, and continue when it drops.
- After a cancel or error, ignore leftover chunks until the next `FILE_OFFER`.
- Clean the file name before using it.
- Receiving more bytes than `size` is an error.

## Not in version 1

Resume after disconnect, file hash check, nearby device discovery.