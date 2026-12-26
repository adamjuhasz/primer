# Adult studio

Use Node 24.11.1 and run from `parent-tools`. Start with the offline mock. The studio signs TEST packs only. Production signing requires separate key custody and owner approval.

```sh
npm ci
npm test
npm run primer -- generate --theme forest --count 10 --provider mock
npm run primer -- review --collection forest --bind 127.0.0.1
```

Open the printed URL in a private browser window. Treat it as a session credential. The listener uses loopback, a random port, a session cookie and origin checks for decisions. It closes after an hour or when you press Ctrl+C.

Inspect each normalized image. Approve individual original pictures only. Reject disturbing scenes, graphic errors, violence, sexual content, personal identities, brands and text. Preview the selected sequence and ending before closing the session. A browser font may differ from Android's serif font.

```sh
npm run primer -- pack --collection forest --key test --out ../fixtures/packs/forest.primer
npm run primer -- verify --pack ../fixtures/packs/forest.primer
```

Each theme (`forest`, `dinosaur`, `colors`) has ten fixed prompts. Ask for 1–10 images. The studio stores private sources, normalized JPEGs, a ledger and separate SHA-256 decisions under `~/.primer-studio/<theme>`. It refuses to overwrite an existing collection or output. Keep personal media and child data outside this workflow. Archive a finished collection privately before starting another with the same theme.

Sources must be single JPEG, PNG or WebP images within 8 MiB, 12 megapixels and 6000 pixels per side. Sharp applies EXIF orientation, center crops, flattens transparency and encodes metadata-free 480 × 640 JPEGs. Changes to approved bytes stop publication. Pending and rejected images are excluded. A completed batch with at least one approval is required.

## Optional paid provider

The OpenRouter adapter has only been tested with simulated responses. An adult aged 18 or older must check current eligibility and terms before independent use. See the [terms](https://openrouter.ai/terms) and [Images API](https://openrouter.ai/docs/guides/overview/multimodal/image-generation). The mock and test commands do not contact the provider.

An explicitly requested live dry run queries the public catalog and prints prompts, price and estimate without sending a generation request. Set your own approved model, routing tag and budget in integer millionths of a US dollar.

```sh
npm run primer -- generate --theme forest --count 2 --provider openrouter --live --adult \
  --model "$MODEL" --route "$ROUTE" --budget "$BUDGET" --dry-run
```

For an independently authorized paid job, replace `--dry-run` with `--approve --price "$PRICE"` using the exact quoted unit price. Supply `OPENROUTER_API_KEY` through the process environment only. The adapter checks the catalog again and accepts a single unambiguous positive per-image rate. It pins the provider, disables fallback and requests inline base64. URL responses and redirects are refused.

The local budget is a reservation estimate. Provider billing may differ. The studio serializes requests, uses one attempt with a 45-second timeout and records uncertainty before sending. Inspect `ledger.json` and reconcile any uncertain or incomplete charges with the provider before considering another job. Never blindly retry. The review decisions record which completed images were rejected.

## Local browser regression

If Puppeteer 25.4.0 and desktop Chrome are already installed, run `NODE_PATH=$(npm root -g) node parent-tools/test/browser.mjs` from the repository root. The optional check uses a fresh profile, synthetic pages and a private temporary job. It verifies Chrome's actual form submissions, the filtered preview, desktop dimensions and a narrow viewport. No paid provider is selected. See `.local/evidence/studio.png` and `.local/evidence/preview.png`.

Use `make review-demo SERIAL=emulator-5574` with the API 36 AVD running for a separate loopback simulation that signs three mock approvals, checks the rejected hash was excluded, imports the result, navigates to the ending and requests rollback to the previous demo. Neither check confers production approval.
