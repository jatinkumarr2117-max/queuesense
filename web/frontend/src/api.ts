import axios, { type AxiosError } from 'axios'

type ApiErrorBody = { detail?: string; message?: string; error?: string }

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
  if (axios.isAxiosError<ApiErrorBody>(error)) {
    const axiosError = error as AxiosError<ApiErrorBody>
    const serverMessage = axiosError.response?.data?.detail
      || axiosError.response?.data?.message
      || axiosError.response?.data?.error
    if (serverMessage) return serverMessage
    if (axiosError.code === 'ECONNABORTED' || axiosError.code === 'ETIMEDOUT') {
      return 'The server took too long to respond. Check your connection and try again.'
    }
    if (!axiosError.response) {
      return 'Cannot reach QueueSense right now. Check that the backend is running and try again.'
    }
    if (axiosError.response.status === 401) {
      return 'Your session has expired or you are not signed in. Sign in again to continue.'
    }
    if (axiosError.response.status === 403) {
      return 'You do not have permission to perform this action.'
    }
    if (axiosError.response.status >= 500) {
      return 'The server encountered a problem. Your data may not have been saved; refresh before retrying.'
    }
    return axiosError.message || 'The request could not be completed. Please try again.'
  }
  if (error instanceof Error) return error.message
  return 'Something went wrong. Please try again.'
}

export default api
