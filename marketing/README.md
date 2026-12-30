# marketing

Builds the flag coloring PDFs and the vertical videos. Outputs are not committed (this repository is public).

    npm i --prefix <deps> flag-icons world-countries @fontsource/alexandria
    DEPS=<deps> node book.js <out>            # free sample + 195-flag book (PDF)
    DEPS=<deps> node render.js <out> [id...]  # 1080x1920 MP4, needs playwright and ffmpeg
