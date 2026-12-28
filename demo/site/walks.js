// Eight made-up walks. Each has a small drawn picture: sky, hill or sea, and one thing to see.
const WALKS = [["Harbor loop", 4, "Old boats and the fish market", "#ffd9b8", "#3b7ea1"], ["Lighthouse trail", 7, "Along the cliffs, with benches", "#ffb199", "#6b3df0"],
  ["Pine hill climb", 5, "Steep, then a wide view", "#cfeedd", "#2e7d5b"], ["River meadow", 6, "To the old stone bridge", "#d7ecff", "#4f9d69"],
  ["Castle steps", 3, "A small museum and a cafe", "#e6dcff", "#8a6fb8"], ["Night market", 2, "Short and flat, after seven", "#2b2350", "#f0713a"],
  ["Seal bay path", 8, "A quiet beach at the end", "#c8f0f2", "#2a9d9d"], ["Old railway line", 11, "Two tunnels, bring a light", "#ffe7a8", "#8b5e3c"]];
function art(n) {
  const [, , , sky, land] = WALKS[n], x = 60 + n * 37 % 200;
  const extra = n === 1 ? `<path d="M225 84l5-46h12l5 46z" fill="#fff"/><path d="M228 60h16v9h-17z" fill="#e4572e"/><circle cx="236" cy="34" r="7" fill="#ffe08a"/>` : `<circle cx="${x}" cy="38" r="16" fill="#fff" opacity=".85"/>`;
  return `<svg class="art" viewBox="0 0 320 120" preserveAspectRatio="xMidYMid slice"><rect width="320" height="120" fill="${sky}"/><path d="M0 92Q80 ${50 + n * 5 % 25} 160 86T320 74V120H0z" fill="${land}" opacity=".55"/>${extra}<path d="M0 104Q90 78 180 100T320 92V120H0z" fill="${land}"/></svg>`;
}
