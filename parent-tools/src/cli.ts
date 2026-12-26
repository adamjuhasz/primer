import { parseArgs } from 'node:util'
import { homedir } from 'node:os'
import { join } from 'node:path'
import { verifyPack } from './pack.ts'
import { generate, collection, publish, read } from './studio.ts'
import { mock, openRouter, prompts, type Theme } from './provider.ts'
import { review } from './review.ts'

async function main() {
  const [command, ...args] = process.argv.slice(2)
  const { values: v } = parseArgs({
    args,
    options: {
      theme: { type: 'string' },
      count: { type: 'string' },
      provider: { type: 'string' },
      collection: { type: 'string' },
      bind: { type: 'string' },
      key: { type: 'string' },
      out: { type: 'string' },
      pack: { type: 'string' },
      live: { type: 'boolean' },
      adult: { type: 'boolean' },
      'dry-run': { type: 'boolean' },
      approve: { type: 'boolean' },
      model: { type: 'string' },
      route: { type: 'string' },
      budget: { type: 'string' },
      price: { type: 'string' },
    },
  })
  const root = join(homedir(), '.primer-studio')
  if (command === 'verify' && v.pack) {
    const metadata = await verifyPack(read(v.pack, 60 * 1024 * 1024))
    console.log(
      'Verified TEST pack',
      metadata.packId,
      metadata.revision,
      metadata.pages.length,
      'pages',
    )
    return
  }
  if (command === 'generate' && v.theme) {
    collection(root, v.theme)
    const theme = v.theme as Theme
    const count = Number(v.count ?? '10')
    if (!Number.isInteger(count) || count < 1 || count > 10) throw Error('Count')
    const live = v.provider === 'openrouter'
    if (
      live &&
      (!v.live ||
        !v.adult ||
        !v.model ||
        !v.route ||
        !v.budget ||
        (!v['dry-run'] && (!v.approve || !v.price)))
    )
      throw Error('Explicit authorization required')
    if (!live && (v.live || (v.provider && v.provider !== 'mock'))) throw Error('Provider')
    const provider = live ? openRouter(v.model!, v.route!) : mock(theme)
    const budget = Number(v.budget ?? 0)
    if (!Number.isSafeInteger(budget) || budget < 0 || (live && !budget)) throw Error('Budget')
    if (v['dry-run']) {
      const price = await provider.quote()
      console.log({
        model: v.model ?? 'mock',
        route: v.route,
        count,
        price,
        estimate: price * count,
        budget,
        prompts: prompts(theme, count),
      })
      if (price * count > budget) throw Error('Budget')
      return
    }
    await generate(root, theme, count, provider, v.model ?? 'mock', budget, Number(v.price ?? 0))
    console.log('Ready for review', theme)
    return
  }
  if (command === 'review' && v.collection && (v.bind ?? '127.0.0.1') === '127.0.0.1') {
    const { server, token } = review(collection(root, v.collection))
    server.listen(0, '127.0.0.1', () => {
      console.log('Private review session. Open in a private browser window. Stop with Ctrl+C.')
      console.log(
        'http://127.0.0.1:' + (server.address() as { port: number }).port + '/start/' + token,
      )
    })
    return
  }
  if (command === 'pack' && v.collection && v.key === 'test' && v.out) {
    await publish(collection(root, v.collection), v.out)
    console.log('Published TEST pack')
    return
  }
  throw Error('Usage')
}

main().catch(() => {
  console.error(
    'Studio stopped. Check arguments, private ledger, budget, and approval state. See docs/PARENT.md.',
  )
  process.exitCode = 1
})
