import { createServer } from 'node:http'
import { randomBytes, timingSafeEqual } from 'node:crypto'
import { join } from 'node:path'
import { decision, pages, save } from './studio.ts'

// Match PageView.night at the book's design size.
const stars = Array.from({ length: 29 }, (_, j) => {
  const i = j + 1
  return `<circle cx="${(i * 137) % 480}" cy="${((i * i * 17) % 353) + 12}" r="${(i % 3) + 1}"/>`
}).join('')
const ending = `<svg width="480" height="640" role="img" aria-label="The end" fill="#ffdfa0">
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
          const preview = req.url === '/preview'
          const cards = list.map(({ digest, index }) => {
            const status = decision(dir, digest)
            if (preview && status !== 'approve') return ''
            return `<article id="item-${index}"><img src="/${digest}" width="480" height="640" alt="Picture ${index + 1}">
          ${
            preview
              ? ''
              : `<form method="post" action="/${digest}"><strong>${index + 1} · ${status}</strong>
          <button name="action" value="approve">Approve</button><button name="action" value="reject">Reject</button></form>`
          }</article>`
          })
          res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' }).end(`<!doctype html>
          <title>Primer Studio</title><style>body{font:18px system-ui;background:#f6f1e7;color:#20344f;padding:2rem}
          main{display:grid;grid-template-columns:repeat(auto-fit,480px);gap:2rem}img,svg{border-radius:18px}
          form{display:flex;align-items:center;justify-content:space-between;padding:1rem 0}
          button{font:inherit;padding:.5rem 1rem;border-radius:2rem;border:1px solid #20344f;background:white;color:inherit}</style>
          <h1>${preview ? 'Approved book' : 'Review each picture'}</h1>
          <a href="${preview ? '/' : '/preview'}">${preview ? 'Back to review' : 'Preview approved book'}</a>
          <p>${preview ? '' : 'Reject disturbing scenes, errors, violence, sexual content, identities, brands and text.'}</p>
          <main>${cards.join('')}${preview ? ending : ''}</main>`)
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
