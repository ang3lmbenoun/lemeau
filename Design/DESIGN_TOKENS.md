# Lemeau UI tokens (measured from "Mock UI .png")

Colors were sampled from pixels of the mock, so they are close, not official. Fonts are my best match (about 60% sure); I will compare side by side when the screen is built and adjust.

## Color
| Token | Hex | Where |
|---|---|---|
| bg | #F6F3F0 | page background, canvas |
| sidebar | #F2EEEB | left navigation |
| surface | #FBFAF8 | cards, nodes, chat panel (near white, warm) |
| surface-bubble | #F0EBED | companion chat bubbles |
| line | #E6E0DC | hairline borders, dividers |
| primary | #634BFC | Publish button, toggle, send button |
| primary-soft | #E5DFF3 | selected nav item, badges |
| primary-border | #8379EE | active node outline |
| link | #4B3AE0 | "View full report", "View all" |
| ink | #111114 | titles |
| text | #41415F | body copy |
| muted | #6B6E80 | secondary labels, timestamps |
| warn-bg / warn | #F7E8D4 / #D9822B | expiring connection, warning icon |
| ok | #048A41 | "All healthy" dot |
| danger | #D64550 | failed Slack message icon |

## Type
- Display (wordmark "Lemeau." with a violet dot, page titles like "Job Opportunities Tracker"): a high-contrast serif. Plan: Newsreader (free, Google Fonts), 56px titles, 40px wordmark.
- UI (everything else): Inter, 14px base, 13px captions, 600 weight for node titles and tabs.

## Shape and space
- Radius: cards and nodes 14px, buttons and inputs 10px, chips and pills fully round, portrait 14px rounded square.
- Shadows: very soft, 0 1px 2px + 0 8px 24px at about 6% black. Active node adds a 1.5px primary-border outline.
- Canvas: dotted grid at 24px, dots at about 8% ink.

## Layout (1536px wide mock)
1. Left sidebar, 200px: wordmark; nav Home, Workflows (selected), Runs, Inbox (badge), Connections, Templates; "Needs you (3)" list with icons; user row at the bottom.
2. Top bar: breadcrumb, search with Ctrl/Cmd+K, connection pill (Google, expires in N days), mode selector (Rehearsal), bell.
3. Main column: status chip (Draft), serif title, one-line description, action buttons (more, Rehearse, Publish split button), rehearsal status strip, tabs (Canvas, Settings, Activity, Versions), zoom controls, canvas with node cards connected by arrows, and below it a split panel: node settings on the left, recent events on the right.
4. Right companion panel, about 350px: portrait with name, role ("Your operations partner"), health line, "..." menu (Change appearance, Rename companion, Voice and personality, Help and support); chat bubbles with small portrait avatars and timestamps; Activity card; quick-reply chips; input with send button; footer line "can make changes, run tests, and explain results".

## Scope note
The mock shows the finished product. Phase 2 builds the shell, sidebar, top bar and the full companion panel (builder, onboarding, chat). The canvas, node settings and rehearsal areas stay as honest placeholders until Phase 3.
