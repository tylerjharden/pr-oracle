export function formatRate(value: number | null): string {
  if (value == null) {
    return "n/a";
  }
  return `${(value * 100).toFixed(1)}%`;
}

export function formatTokens(value: number): string {
  return new Intl.NumberFormat("en-US").format(value);
}
