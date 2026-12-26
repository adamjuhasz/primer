import sharp from 'sharp'
import { art } from './art.ts'

export const themes = {
  forest: [
    'a sunlit clearing',
    'wildflowers',
    'a brook',
    'a pine grove',
    'a winding path',
    'a hill at dusk',
    'a twilight meadow',
    'a moonlit valley',
    'a field of stars',
    'a quiet moon',
  ],
  dinosaur: [
    'an egg',
    'a fern',
    'a pebble',
    'a small pond',
    'a leaf',
    'a cloud',
    'a flower',
    'a hill',
    'a butterfly',
    'a cozy nest',
  ],
  colors: [
    'scarlet',
    'orange',
    'yellow',
    'jade',
    'turquoise',
    'blue',
    'violet',
    'rose',
    'cream',
    'gold',
  ],
}
export type Theme = keyof typeof themes
export function prompts(theme: Theme, count: number) {
  const subject = {
    forest: 'a little cream rabbit in a coral scarf',
    dinosaur: 'a friendly green baby dinosaur',
    colors: 'a stack of smooth round stones',
  }[theme]
  return themes[theme]
    .slice(0, count)
    .map(
      (scene) =>
        `Original gentle geometric picture book illustration of ${subject} with ${scene}. Portrait 3:4, centered subject, soft colors, no text or logos.`,
    )
}
export interface Provider {
  listModels(): Promise<string[]>
  quote(): Promise<number>
  generate(
    prompt: string,
    index: number,
  ): Promise<{
    media: Buffer
    mime: string
    cost: number | null
    usage?: Record<string, number>
    requestId: string | null
    provider: string
  }>
}
export const mock = (theme: Theme): Provider => ({
  async listModels() {
    return ['mock']
  },
  async quote() {
    return 0
  },
  async generate(_, index) {
    const step = index * 11
    return {
      media: await sharp(art(step, theme)).png().toBuffer(),
      mime: 'image/png',
      cost: 0,
      requestId: 'mock-' + index,
      provider: 'mock',
    }
  },
})

const endpoint = 'https://openrouter.ai/api/v1/images'
const maximum = 8 * 1024 * 1024
export class ProviderError extends Error {
  uncertain: boolean
  constructor(message: string, uncertain = true) {
    super(message)
    this.uncertain = uncertain
  }
}

async function request(url: string, init: RequestInit, transport: typeof fetch) {
  const response = await transport(url, {
    ...init,
    redirect: 'error',
    signal: AbortSignal.timeout(45_000),
  })
  if (!response.ok) {
    await response.body?.cancel()
    throw new ProviderError('HTTP ' + response.status, ![401, 429].includes(response.status))
  }
  if (!response.body || Number(response.headers.get('content-length')) > 12 * 1024 * 1024)
    throw Error('Response size')
  const chunks: Buffer[] = []
  let size = 0
  for await (const chunk of response.body) {
    size += chunk.length
    if (size > 12 * 1024 * 1024) throw Error('Response size')
    chunks.push(Buffer.from(chunk))
  }
  return { value: JSON.parse(Buffer.concat(chunks).toString('utf8')), headers: response.headers }
}

export function openRouter(
  model: string,
  route: string,
  transport: typeof fetch = fetch,
): Provider {
  if (
    model.length > 120 ||
    route.length > 80 ||
    !/^[a-z0-9_-]+\/[a-z0-9_.-]+$/.test(model) ||
    !/^[a-z0-9_-]+$/.test(route)
  )
    throw Error('Model or route')
  return {
    async listModels() {
      const { value } = await request(endpoint + '/models', {}, transport)
      return value.data.map((item: { id: string }) => item.id)
    },
    async quote() {
      if (!(await this.listModels()).includes(model)) throw Error('Model unavailable')
      const { value } = await request(endpoint + '/models/' + model + '/endpoints', {}, transport)
      const matches = value.endpoints.filter(
        (item: { provider_tag: string }) => item.provider_tag === route,
      )
      const pricing = matches[0]?.pricing
      const price = pricing?.[0]
      if (
        matches.length !== 1 ||
        pricing?.length !== 1 ||
        price.billable !== 'output_image' ||
        price.unit !== 'image' ||
        price.variant ||
        !Number.isFinite(price.cost_usd) ||
        price.cost_usd <= 0
      )
        throw Error('Unknown price')
      return Math.ceil(price.cost_usd * 1_000_000)
    },
    async generate(prompt) {
      const key = process.env.OPENROUTER_API_KEY
      if (!key) throw new ProviderError('Missing key', false)
      const body = JSON.stringify({
        model,
        prompt,
        n: 1,
        response_format: 'b64_json',
        provider: { only: [route], allow_fallbacks: false, data_collection: 'deny' },
      })
      const { value, headers } = await request(
        endpoint,
        {
          method: 'POST',
          body,
          headers: { authorization: 'Bearer ' + key, 'content-type': 'application/json' },
        },
        transport,
      )
      const entry = value.data?.[0]
      const encoded = entry?.b64_json
      if (
        value.data?.length !== 1 ||
        entry.url ||
        typeof encoded !== 'string' ||
        !encoded.length ||
        encoded.length > Math.ceil(maximum / 3) * 4
      )
        throw Error('Expected inline bytes')
      const media = Buffer.from(encoded, 'base64')
      if (media.length > maximum || media.toString('base64') !== encoded)
        throw Error('Invalid base64')
      const cost = value.usage?.cost
      const requestId = headers.get('x-generation-id')
      return {
        media,
        mime: entry.media_type ?? (media[0] === 255 ? 'image/jpeg' : 'image/png'),
        usage: Object.fromEntries(
          ['prompt_tokens', 'completion_tokens', 'total_tokens']
            .filter((name) => Number.isSafeInteger(value.usage?.[name]) && value.usage[name] >= 0)
            .map((name) => [name, value.usage[name]]),
        ),
        cost: Number.isFinite(cost) && cost >= 0 ? cost : null,
        requestId: requestId && /^[\w-]{1,100}$/.test(requestId) ? requestId : null,
        provider: route,
      }
    },
  }
}
