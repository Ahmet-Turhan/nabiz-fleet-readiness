// Demo modu (Faz 6, A7): zamanı ilerleten düğmeler yalnızca açıkken görünür. Tarayıcıda hatırlanır;
// adres çubuğundaki ?demo=1 / ?demo=0 hatırlanan değeri ezer (video çekimi ve sunum için).
export const DEMO_STORE = 'nabiz.demo'

/** Başlangıç değeri: önce adres parametresi, yoksa kayıtlı değer, yoksa kapalı. */
export function initialDemo(search: string, stored: string | null): boolean {
  const q = new URLSearchParams(search).get('demo')
  if (q === '1' || q === '0') return q === '1'
  return stored === '1'
}
