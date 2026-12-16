export async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, options)
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(typeof payload?.detail === 'string' ? payload.detail : 'Request failed. Please try again.')
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}
