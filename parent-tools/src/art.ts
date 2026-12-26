// Synthetic TEST illustrations. A little rabbit crosses the valley at dusk.
const disk = (x: number, y: number, r: number, fill: string, h = r) =>
  `<ellipse cx="${x}" cy="${y}" rx="${r}" ry="${h}" fill="${fill}"/>`
const path = (d: string, fill: string) => `<path d="${d}" fill="${fill}"/>`
const repeat = (count: number, draw: (i: number) => string) =>
  Array.from({ length: count }, (_, i) => draw(i)).join('')
const ink = '#20344f'
const cream = '#fff5d6'
const coral = '#f56a50'
const gold = '#ffc663'

function rabbit(step: number) {
  const ears = repeat(
    2,
    (i) =>
      `<g transform="rotate(${i ? 16 : -12} ${i * 54 - 27} -64)">${disk(i * 54 - 27, -111, 21, cream, 60)}${disk(i * 54 - 27, -115, 10, '#ffa699', 42)}</g>`,
  )
  return (
    ears +
    disk(-56, 74, 27, cream) +
    disk(0, 55, 57, cream, 73) +
    disk(-37, 111, 33, cream, 18) +
    disk(39, 111, 33, cream, 18) +
    path('M-25 -2 Q-87 7 -128 -21 L-118 10 L-133 29 Q-51 43 -15 19Z', coral) +
    disk(0, 9, 57, coral, 22) +
    disk(0, -39, 75, cream, 61) +
    repeat(
      2,
      (i) =>
        disk(i * 58 - 23, -42, 6, ink, step % 10 === 9 ? 2 : 9) +
        disk(i * 84 - 37, -22, 15, '#ffa699', 8),
    ) +
    path('M0 -30Q7 -34 14 -30Q8 -17 0 -30', ink) +
    path('M-5 -16 Q7 -6 18 -16 Q7 2 -5 -16', ink) +
    disk(2, 61, 17, '#f4d7af', 26) +
    disk(8, 56, 16, cream, 26)
  )
}

export function art(step: number, theme = 'forest') {
  const chapter = Math.floor(step / 10)
  const sky = [
    '#70c5d8',
    '#78c6dc',
    '#87cee0',
    '#7ebacc',
    '#759fbf',
    '#827eb3',
    '#575e99',
    '#3f507f',
    '#293b69',
    '#17294d',
  ][chapter]
  const night = chapter >= 5
  const ground = night ? '#26877f' : '#70b66d'
  const plants = repeat(18, (i) => {
    const x = ((i * 79 + step * 23) % 520) - 20
    const y = 560 + ((i * 37) % 90)
    return `<g transform="translate(${x} ${y})">${path('M0 0 Q-27 -32 -22 -42 Q0 -38 0 -8 Q7 -39 21 -36 Q27 -14 0 0', '#175d62')}${disk(0, -42, 12, i % 2 ? cream : coral)}${disk(0, -42, 5, gold)}</g>`
  })
  const trees = repeat(7, (i) => {
    const x = i * 84 - ((step * 13) % 84)
    const y = 335 + Math.sin(i + step * 0.3) * 22
    return `<g transform="translate(${x} ${y})">${path('M-5 0L-3 -93H4L6 0', ink)}${path('M-43 -22L-22 -65H-34L0 -150L32 -65H20L43 -22Z', i % 2 ? '#267677' : '#16586a')}</g>`
  })
  const lights = repeat(night ? 26 : 4, (i) => {
    const x = (i * 137 + step * 5) % 480
    const y = (i * 73 + step * 2) % 200
    return night
      ? `<g transform="translate(${x} ${y})">${path('M0 -9L2 -2L8 0L2 2L0 9L-2 2L-8 0L-2 -2', gold)}</g>`
      : disk(x, y, 50, '#fff9db', 11)
  })
  const x = 189 + Math.sin(step * 0.31) * 55
  const y = 412 + Math.cos(step * 0.7) * 8
  const face =
    theme === 'dinosaur'
      ? disk(0, 39, 88, '#b8df8a', 95) +
        disk(25, -54, 77, '#b8df8a', 53) +
        disk(50, -62, 7, ink) +
        disk(86, -45, 10, coral) +
        disk(-62, 113, 29, '#b8df8a', 13) +
        disk(48, 113, 29, '#b8df8a', 13)
      : theme === 'colors'
        ? repeat(6, (i) =>
            disk(
              0,
              91 - i * 31,
              90 - i * 8,
              [coral, gold, cream, '#83ca99', '#28657b', '#bb79b9'][i],
              29,
            ),
          )
        : rabbit(step)
  return Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="480" height="640">
    <rect width="480" height="640" fill="${sky}"/>
    ${lights}${disk(370, 78 + Math.sin(step * 0.05) * 36, 54, night ? cream : gold)}
    ${night ? disk(390, 58 + Math.sin(step * 0.05) * 36, 48, sky) : ''}
    ${path('M0 300Q175 80 335 278Q400 125 480 190V640H0', night ? '#41567e' : '#79a99e')}
    ${trees}
    ${path('M0 312Q200 280 320 346Q420 395 480 323V640H0', ground)}
    ${path('M0 460Q115 404 230 447Q374 494 480 416V526Q360 569 258 540Q130 490 0 578Z', night ? '#d89e7c' : '#f6cd8c')}
    ${disk(x, y + 126, 102, '#bc896f', 13)}
    <g transform="translate(${x} ${y})">${face}</g>
    ${plants}
  </svg>`)
}
