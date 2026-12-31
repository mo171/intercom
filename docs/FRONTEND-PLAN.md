# Frontend plan: smooth, steady, premium

Goal: nothing waits without showing it, nothing blinks, and the chat feels made by people who care. Always measure on a production build (`pnpm preview`): `pnpm dev` compiles pages on demand and is much slower.

## What was wrong (31 Dec 2026, production build on this computer)

| What you feel                      | Measured                          | Cause                                                                    |
| ---------------------------------- | --------------------------------- | ------------------------------------------------------------------------ |
| Switching conversations lags       | 1.0 to 1.5 s, nothing moves       | Every click waited for the server, even for a conversation seen before   |
| Switching pages freezes            | 0.5 to 1.6 s                      | No loading state, and visited pages were thrown away                     |
| The inbox blinks after a reload    | "Hydration failed" error          | The server drew grey bars, the browser drew messages, React started over |
| Avatars show a letter, then a face | On every mount                    | The picture was only added after a check in the browser                  |
| Replies arrive in jumps            | A block of words at a time        | Text was painted as it came from the network                             |
| Everything redraws while typing    | Every word                        | Avatars were generated again and no message was memoized                 |
| The chat bubble is stiff           | No motion                         | The window was created and destroyed, and the iframe jumped in size      |
| The bubble is heavy                | ~290 KB on top of the 128 KB base | The whole chat loaded before anyone clicked                              |

## What Intercom does

Its window grows out of the button's corner in 0.3 s with a slight overshoot and fades in within 0.08 s. The two icons turn past each other in 0.16 s. Shadows are soft and neutral. The window is never rebuilt.

## Steps

1. **Chat bubble.** The window stays mounted and grows from the button; the icons cross-turn; the iframe keeps one size and is only clipped, so nothing jumps. The chat's code loads when the page is idle or on hover.
2. **Messages.** A message keeps its place when the server confirms it. The typing dots turn into the reply. Text flows at an even pace, and scrolling follows it softly.
3. **Room for the chat.** Sidebar 288 → 224 px. The list and details keep their width in pixels, so the conversation gets all the extra space.
4. **Inbox.** Conversations open in the browser without a server trip and load on hover. Replies and state changes show at once and roll back if they fail.
5. **Pages.** Each section has a quiet loading state, visited ones stay ready for a minute, and hovering a link loads it.
6. **No blinking.** The server and the browser draw the same first frame. Avatars are drawn once.

## Landing page and dashboard layout (second round)

| What you feel                     | Measured                                                     | Cause and fix                                                                                                                                                            |
| --------------------------------- | ------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| The background comes in late      | 13.9 MB, 21 s to download                                    | Hosted elsewhere and huge. Now 1 MB (0.2 MB on phones) from our own server, cached for a year                                                                            |
| Everything waits after a reload   | 0.6 s freeze before the first frame                          | The pixel font stored 433,000 points. Its squares are merged now: 10,000 points, same look                                                                               |
| The Dashboard button comes late   | After the page's scripts and a request                       | The server picks the button, so it's in the first frame, in the phone menu too                                                                                           |
| White flash between two sections  | The whole browser window vanished for a frame, on every pass | Windows gives a plain video a screen layer of its own and drops it when the video scrolls away. The video has a filter now, so it is drawn into the page: 0 in 32 passes |
| Blank areas on a very fast scroll | 3 of 6 fast scrolls                                          | The browser could not paint in time. See "Keeping scrolling clean" in DESIGN.md                                                                                          |
| A click seems to do nothing       | Up to seconds in dev                                         | Every link, page and pane shows the shadcn `Spinner` while it loads                                                                                                      |
| Cards pop up while scrolling      | Every section                                                | They faded in while already on screen. They don't animate any more                                                                                                       |
| Empty space beside the content    | Up to a third of the page                                    | Pages were capped at 64rem. They have a second column with something useful in it (`PageColumns`)                                                                        |

## Limits to hold (production build)

| Measure                              | Limit          |
| ------------------------------------ | -------------- |
| Largest content painted (LCP)        | 2.5 s          |
| Reaction to a click (INP)            | 200 ms         |
| Layout shift (CLS)                   | 0.1, aim for 0 |
| Opening a conversation seen before   | 100 ms         |
| Bubble script before the first click | 200 KB         |
| Hydration errors                     | 0              |

## Decisions

- **No Lenis.** It replaces the browser's own scrolling with script. That adds work on every frame and gets in the way of panes that scroll on their own, which is most of this app.
- **No animation library.** CSS covers all of it.
- Motion only answers something a person did or something that arrived, and it respects "reduce motion".
