# newbroman.github.io

Root user site, live at https://newbroman.github.io/

- `index.html` is the one-page home: the Newborough Warren research (report, summaries, tools,
  monitoring) at the top, then every live app with links to it and its source.
  When an app is added, retired or renamed, or a research document or tool moves, update it here.
- `.well-known/assetlinks.json` lets the Polski Trener Android app open full screen
  instead of falling back to Chrome. `_config.yml` makes sure GitHub Pages publishes it.
  The fingerprint must match the app's signing certificate (see the `Polska` repo README).

## Links page

`links/` is a simple page of links for the Hollingham Apps YouTube channel and anywhere else that needs one address: https://newbroman.github.io/links/

To change what it shows, edit `links/links.txt` (one link per line as `Title | address | description`, with `== Heading` starting a group). `links/index.html` only displays that file and does not need editing.
