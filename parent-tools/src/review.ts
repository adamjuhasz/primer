import { createServer } from 'node:http'
import { randomBytes, timingSafeEqual } from 'node:crypto'
import { join } from 'node:path'
import { decision, pages, save } from './studio.ts'

// Match PageView.night at the book's design size.
const stars = Array.from({ length: 29 }, (_, j) => {
  const i = j + 1
  return `<circle cx="${(i * 137) % 480}" cy="${((i * i * 17) % 353) + 12}" r="${(i % 3) + 1}"/>`
}).join('')
const ending = `<svg width="480" height="640" viewBox="0 0 480 640" role="img" aria-label="The end" fill="#ffdfa0">
  <rect width="480" height="640" fill="#182642"/>
  ${stars}
  <circle cx="240" cy="226" r="79"/>
  <circle cx="275" cy="194" r="72" fill="#182642"/>
  <circle cx="355" cy="888" r="498" fill="#315a67"/>
  <circle cx="32" cy="930" r="482" fill="#244654"/>
  <circle cx="385" cy="1100" r="570" fill="#112e40"/>
  <text x="240" y="467" font-size="34" font-family="serif" text-anchor="middle">The end</text>
</svg>`

export function review(dir: string) {
  const token = randomBytes(32).toString('hex')
  const cookie = Buffer.from('primerSession=' + token)
  const server = createServer(
    { requestTimeout: 10000, headersTimeout: 5000, maxHeaderSize: 8192 },
    async (req, res) => {
      const origin = 'http://127.0.0.1:' + (server.address() as { port: number }).port
      res.setHeader('Cache-Control', 'no-store')
      res.setHeader('Referrer-Policy', 'no-referrer')
      res.setHeader('X-Content-Type-Options', 'nosniff')
      res.setHeader(
        'Content-Security-Policy',
        "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'",
      )
      const reject = () => {
        res.writeHead(403).end()
      }
      try {
        if (req.headers.host !== origin.slice(7)) return reject()
        if (req.method === 'GET' && req.url === '/start/' + token) {
          res.writeHead(303, {
            'Set-Cookie': cookie.toString() + '; HttpOnly; SameSite=Strict; Path=/',
            Location: '/',
          })
          return res.end()
        }
        const supplied = Buffer.from(
          req.headers.cookie?.split('; ').find((value) => value.startsWith('primerSession=')) ?? '',
        )
        if (supplied.length !== cookie.length || !timingSafeEqual(cookie, supplied)) return reject()
        const list = pages(dir)
        const page = list.find((item) => req.url === '/' + item.digest)
        if (req.method === 'GET' && page) {
          res.writeHead(200, { 'Content-Type': 'image/jpeg' }).end(page.image)
        } else if (
          req.method === 'POST' &&
          page &&
          req.headers.origin === origin &&
          req.headers['content-type']?.split(';')[0] === 'application/x-www-form-urlencoded'
        ) {
          let body = ''
          req.setEncoding('utf8')
          for await (const chunk of req) {
            body += chunk
            if (body.length > 256) return reject()
          }
          const action = new URLSearchParams(body).get('action')
          if (action !== 'approve' && action !== 'reject') return reject()
          save(join(dir, page.digest + '.decision'), {
            digest: page.digest,
            action,
            date: new Date().toISOString(),
          })
          res.writeHead(303, { Location: '/#item-' + page.index }).end()
        } else if (req.method === 'GET' && ['/', '/preview'].includes(req.url ?? '')) {
          // Chrome sends Origin: null for form POSTs from no-referrer pages.
          // Keep the session bootstrap URL private and require the real loopback origin.
          res.setHeader('Referrer-Policy', 'same-origin')
          const preview = req.url === '/preview'
          const cards = list.map(({ digest, index }) => {
            const status = decision(dir, digest)
            if (preview && status !== 'approve') return ''
            const label =
              status === 'approve' ? 'Approved' : status === 'reject' ? 'Rejected' : 'Pending'
            return `<article id="item-${index}">
              <img src="/${digest}" width="480" height="640" alt="Picture ${index + 1}">
              ${
                preview
                  ? '<footer>Page</footer>'
                  : `
                <form method="post" action="/${digest}" aria-label="Review picture ${index + 1}">
                  <strong class="${status}">Picture ${index + 1} <span>${label}</span></strong>
                  <button name="action" value="approve" aria-pressed="${status === 'approve'}">Approve</button>
                  <button name="action" value="reject" aria-pressed="${status === 'reject'}">Reject</button>
                </form>`
              }
            </article>`
          })
          res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' }).end(`<!doctype html>
          <html lang="en"><head>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <title>Primer Studio · ${preview ? 'Book preview' : 'Review'}</title>
            <style>
              :root {
                --ink: #233b39;
                --paper: #f8f5ec;
                --green: #23614c;
                --red: #943d2c;
                font: 16px/1.5 system-ui, sans-serif;
                color: var(--ink);
                background: var(--paper);
              }
              body { margin: 0 auto; padding: clamp(1rem, 4vw, 4rem) 1rem; max-width: 996px; }
              header { border-top: 2px solid var(--ink); padding: 1.2rem 0 2rem; }
              nav, form, strong { display: flex; align-items: center; flex-wrap: wrap; gap: .6rem; }
              nav { justify-content: space-between; }
              nav strong { font: bold 1.2rem Georgia, serif; }
              a { color: var(--green); font-weight: 600; text-underline-offset: .25em; }
              h1 { font: normal clamp(2.3rem, 6vw, 4rem)/1.1 Georgia, serif; letter-spacing: -.04em; margin: 1.6rem 0 .7rem; }
              p { margin: 0; max-width: 64ch; color: #485b52; }
              main {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(0, 480px));
                justify-content: center;
                gap: 2.5rem 36px;
                counter-reset: page;
              }
              article { scroll-margin-top: 1rem; }
              img, svg { display: block; width: 100%; height: auto; box-shadow: 0 5px 18px #263b3518; }
              footer, form { padding: 1rem 0; border-bottom: 1px solid #cbcfc4; }
              footer { font: italic 1.1rem Georgia, serif; counter-increment: page; }
              footer::after { content: ' ' counter(page); }
              form strong { margin-right: auto; font-size: .95rem; }
              span { font-weight: 500; color: #605943; }
              span::before { content: ''; display: inline-block; background: currentColor; width: .5em; height: .5em; border-radius: 50%; margin-right: .4em; vertical-align: .1em; }
              .approve span { color: var(--green); }
              .reject span { color: var(--red); }
              button {
                padding: .65rem 1rem;
                border-radius: 2rem;
                border: 1px solid currentColor;
                color: var(--green);
                background: transparent;
                font: 600 .95rem system-ui, sans-serif;
                min-height: 44px;
                cursor: pointer;
              }
              button[value="reject"] { color: var(--red); }
              button[aria-pressed="true"] { color: white; background: var(--green); }
              button[value="reject"][aria-pressed="true"] { background: var(--red); }
              button:hover { box-shadow: 0 0 0 2px #293c3526; }
              :focus-visible { outline: 3px solid #386997; outline-offset: 4px; }
              @media (max-width: 1027px) { body { max-width: 480px; } }
              @media (max-width: 480px) {
                form strong { width: 100%; }
                button { flex: 1; }
              }
            </style>
          </head><body>
            <header>
              <nav><strong>Primer Studio</strong>
                <a href="${preview ? '/' : '/preview'}">${preview ? 'Back to review' : 'Preview approved book'}</a>
              </nav>
              <h1>${preview ? 'Approved book' : 'Review each picture'}</h1>
              ${preview ? '' : '<p>Look closely at each picture. Reject disturbing scenes, visual errors, violence, sexual content, personal identities, brands or text.</p>'}
            </header>
            <main>${cards.join('')}${preview ? ending : ''}</main>
          </body></html>`)
        } else reject()
      } catch {
        res.writeHead(400).end()
      }
    },
  )
  server.maxConnections = 12
  const expiry = setTimeout(() => server.close(), 60 * 60 * 1000)
  expiry.unref()
  server.on('close', () => clearTimeout(expiry))
  server.setTimeout(10000)
  return { server, token }
}
