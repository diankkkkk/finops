/** Title Case for headers: capitalizes each word, keeps short connector words
 *  lowercase (except first/last), and leaves acronyms / mixed-case words as-is. */
const SMALL = new Set(['a','an','and','as','at','but','by','for','in','nor','of','on','or','per','the','to','vs','via','with']);
export function titleCase(s: string): string {
  const words = s.split(/(\s+)/);
  const idx = words.map((w, i) => (/\S/.test(w) ? i : -1)).filter((i) => i >= 0);
  const first = idx[0], last = idx[idx.length - 1];
  return words
    .map((w, i) => {
      if (!/\S/.test(w)) return w;
      if (/[A-Z]/.test(w.slice(1)) || /^\d/.test(w)) return w; // acronyms, MTTR, 33.1%
      const lower = w.toLowerCase();
      if (i !== first && i !== last && SMALL.has(lower.replace(/[^a-z]/g, ''))) return lower;
      return w.replace(/(^|[-/(])([a-z])/g, (_m, p, c) => p + c.toUpperCase());
    })
    .join('');
}
