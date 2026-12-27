const panels = [
  ['fight.png', '点亮战场右边的金色灯笼', '灯灭了，点一下金色的灯笼。'],
  ['quiz.png', '左边三条鱼加右边两条鱼，选 5', '数一数小鱼。答对一题，得到两团火。'],
  ['skills.png', '战场上出现两团火，叶刃技能亮起', '一团火出一招。用叶刃吹散海雾！']
]
const image = document.getElementById('scene')
const hint = document.getElementById('hint')
const buttons = [...document.querySelectorAll('[data-step]')]
for (const button of buttons) {
  button.addEventListener('click', () => {
    const [src, alt, tip] = panels[Number(button.dataset.step)]
    for (const item of buttons) item.setAttribute('aria-pressed', String(item === button))
    image.src = src
    image.alt = alt
    hint.textContent = tip
  })
}
