# TerraLink screens in Figma

Figma file (anyone with the link can view):
https://www.figma.com/design/DZRNotJlTcn4hMGl9ox2oY/TerraLink-%E2%80%94-App-screens

The PNGs in this folder are the same eight screens at 2x, so they can be read without opening Figma.

| # | Screen | Figma frame | PNG |
|---|---|---|---|
| 1 | Reports (manager, report open for review) | [13:274](https://www.figma.com/design/DZRNotJlTcn4hMGl9ox2oY/TerraLink-%E2%80%94-App-screens?node-id=13-274) | `01-reports.png` |
| 2 | Task review drawer | [13:535](https://www.figma.com/design/DZRNotJlTcn4hMGl9ox2oY/TerraLink-%E2%80%94-App-screens?node-id=13-535) | `02-task-review-drawer.png` |
| 3 | Satellite comparison, side by side | [60:701](https://www.figma.com/design/DZRNotJlTcn4hMGl9ox2oY/TerraLink-%E2%80%94-App-screens?node-id=60-701) | `03-satellite-comparison.png` |
| 4 | Budget | [60:909](https://www.figma.com/design/DZRNotJlTcn4hMGl9ox2oY/TerraLink-%E2%80%94-App-screens?node-id=60-909) | `04-budget.png` |
| 5 | Water atlas | [60:2](https://www.figma.com/design/DZRNotJlTcn4hMGl9ox2oY/TerraLink-%E2%80%94-App-screens?node-id=60-2) | `05-water-atlas.png` |
| 6 | Ask AI chat | [13:1534](https://www.figma.com/design/DZRNotJlTcn4hMGl9ox2oY/TerraLink-%E2%80%94-App-screens?node-id=13-1534) | `06-ask-ai-chat.png` |
| 7 | Report a problem (public, no sign-in) | [13:97](https://www.figma.com/design/DZRNotJlTcn4hMGl9ox2oY/TerraLink-%E2%80%94-App-screens?node-id=13-97) | `07-report-a-problem-public.png` |
| 8 | Staff login | [13:2](https://www.figma.com/design/DZRNotJlTcn4hMGl9ox2oY/TerraLink-%E2%80%94-App-screens?node-id=13-2) | `08-staff-login.png` |

## How they were made

Each screen was captured from the running app in demo mode (`npm run dev` in `app/`, no backend) at 1440 px wide.
The Water atlas (1440 x 1878), Budget (1440 x 1127) and Satellite comparison (1080 x 953) are captured at their full
height, so nothing is cut off. The other pages are 1440 x 900 and the chat panel is 390 x 600.
The page's computed styles and images were saved into one self-contained HTML file per screen and imported into
Figma as editable frames: real text, boxes and images, not a flat picture. The font is IBM Plex Sans.

Figma sets text a little wider than the browser did, so a few long labels (for example a lake name in a
narrow column) may wrap or clip in Figma where the app shows them on one line. The PNGs show the app as it renders.
