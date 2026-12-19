export function nextCode(prefix: string, existingCodes: string[]): string {
  const re = new RegExp(`^${prefix}-(\\d+)$`, "i");
  let maxNum = 0;
  for (const code of existingCodes) {
    const match = code.trim().match(re);
    if (match) {
      const n = parseInt(match[1], 10);
      if (n > maxNum) maxNum = n;
    }
  }
  return `${prefix}-${String(maxNum + 1).padStart(3, "0")}`;
}
