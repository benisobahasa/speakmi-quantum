# Privacy

SpeakMi Quantum is designed to process everything on your own computer.

* **Library and CLI:** no network access. Nothing is collected.
* **Local server (`speakmi-quantum serve`):** binds to `127.0.0.1` by default and refuses other addresses unless you pass `--allow-remote`. It keeps no state, writes no files, and its log lines contain only the HTTP method, path and status, never request bodies. An optional `--token` can be required in the `X-SpeakMi-Token` header. Request bodies are limited to 1 MB.
* **Browser extension:** sends the selected text or the page's main content **only** to the configured server address, which the extension refuses to use unless it is `127.0.0.1` or `localhost`. It stores display preferences (views, text size, line spacing, line length, colours, server address, optional token) in the browser's local extension storage. It does not read your browsing history, does not run on pages until you click its button (`activeTab`), and has no analytics or accounts.
* **Content-security note:** text from the server is inserted into the page panel with `textContent`, never as HTML.

If you build a model backend that calls an external service, that service's privacy terms apply; the default install contains none.

## For the user study

Participant data must be minimised, anonymised and reported in aggregate, collected only with informed consent and after ethics guidance. No diagnosis is required to take part. See [user-study/protocol.md](user-study/protocol.md).
