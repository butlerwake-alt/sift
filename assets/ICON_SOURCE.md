# SIFT icon source

The approved black / white / gold SIFT mark with four colored indicators is the
canonical brand artwork for favicons, Apple touch icons, PWA icons, maskable
icons, and social previews.

Do not regenerate or replace these files from older teal or dark-theme artwork
during daily paper publishes:

- `favicon.svg`, `brand-mark.svg`, `favicon.ico`, `favicon-16.png`, `favicon-32.png`
- `apple-touch-icon.png`, `icon-192.png`, `icon-512.png`
- `icon-192-maskable.png`, `icon-512-maskable.png`
- `og-*.png`, `sift_icon.png`, `SIFT_email_icon.png`
- `assets/sift-icon-source.png`
- `.nojekyll` (keeps GitHub Pages on a plain static publish)
- `launch.html` and `launch/index.html` (icon-only sharing entry points)

Public share URL for iMessage and social previews:

`https://butlerwake-alt.github.io/sift/launch.html`

That page must keep `twitter:card=summary` and a square `icon-512.png` Open Graph
image. Do not point its `og:image` at `og-*.png` banners or website screenshots.

SIFT is permanently light mode. Publish jobs must not restore a theme toggle or
dark-default presentation.
