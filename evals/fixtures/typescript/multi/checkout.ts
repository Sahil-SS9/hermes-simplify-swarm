import { formatPrice } from "./prices";

export function receipt(items: { name: string; pence: number }[]): string[] {
  return items.map((item) => `${item.name}: ${formatPrice(item.pence)}`);
}
