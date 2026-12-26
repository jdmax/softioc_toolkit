# softioc_toolkit docs page

## Styling

The web page in this folder follows the jdmax pages design guideline:
https://raw.githubusercontent.com/jdmax/jdmax.github.io/main/DESIGN.md

- Group: **Controls software** (`g-epics`, blue), set as a class on `<html>`. No `data-default-theme`: the page follows the system setting, as it did before the restyle.
- The header has no description line under the title, by the author's choice; the intro card covers it.
- The footer is the standard one: `© 2026 James Davis Maxwell` (linked to https://jmaxwell.org/), then a second line with the source, license, pythonSoftIOC, the paper and Jefferson Lab Target Group. theme.js adds the light/dark button at the end of it.
- `index.html` loads the shared https://jmaxwell.org/theme.css and theme.js and defines no colors or fonts of its own. There are a few exceptions:
  - The mock Phoebus screen keeps Phoebus's own widget colors, because it imitates that application.
  - The lab P&ID (`#labsvg`) is always drawn light. Its CSS rule copies the theme's light values, so if theme.css changes its light palette, update that rule to match.
  - The P&ID also uses the theme's full palette, not just the blue group accent. Each kind of line has its own color: He gas green, liquid He blue, vacuum violet, heater power red, serial orange, Ethernet blue dashed. A legend in the drawing names them. Instrument boxes are tinted yellow, network gear blue, temperature bubbles red and pressure bubbles violet.
