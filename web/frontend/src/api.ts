import axios, { type AxiosError } from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '',
  timeout: 15000,
  headers: { 'Content-Type': 'application/json' },
})

api.interceptors.request.use((config) => {
  if (!config.headers.Authorization) {
    const staffToken = sessionStorage.getItem('qs_staff_token')
    if (staffToken) config.headers.Authorization = 'Bearer ' + staffToken
  }
  return config
})

export function errorMessage(error: unknown): string {
  const axiosError = error as AxiosError<{ detail?: string; message?: string }>
  return axiosError.response?.data?.detail
    || axiosError.response?.data?.message
    || axiosError.message
    || 'Something went wrong. Please try again.'
}

export default api
