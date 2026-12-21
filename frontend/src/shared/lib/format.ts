export function money(value: string | number, currency = 'KZT'): string {
  return new Intl.NumberFormat('ru-KZ', { style: 'currency', currency, maximumFractionDigits: 0 }).format(
    Number(value),
  )
}

export function date(value: string): string {
  return new Intl.DateTimeFormat('ru-KZ', { day: 'numeric', month: 'long', year: 'numeric' }).format(
    new Date(value),
  )
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'Попробуйте ещё раз'
}

export function plural(count: number, forms: [string, string, string]): string {
  const mod10 = count % 10
  const mod100 = count % 100
  if (mod10 === 1 && mod100 !== 11) return forms[0]
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return forms[1]
  return forms[2]
}
