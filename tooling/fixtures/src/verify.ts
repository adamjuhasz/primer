import { readFileSync, statSync } from 'node:fs'
import { verifyPack } from './pack.ts'

const [path] = process.argv.slice(2)
if (process.argv.length !== 3 || !path) throw Error('Expected one TEST pack path')
const file = statSync(path)
if (!file.isFile() || file.size > 60 * 1024 * 1024) throw Error('Invalid TEST pack file')
await verifyPack(readFileSync(path))
