// ui/src/utils.ts
// Shared formatting utilities used across pages

export function fmt(dt: string): string {
  try {
    return new Date(dt).toLocaleString();
  } catch {
    return dt;
  }
}

export function money(x: number): string {
  return (x || 0).toLocaleString("ru-RU") + " ₽";
}
