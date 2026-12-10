import { useEffect, useState } from 'react'
import { apiGet } from './api/client'

type ApiStatus = 'checking' | 'ok' | 'down'

function App() {
  const [apiStatus, setApiStatus] = useState<ApiStatus>('checking')

  useEffect(() => {
    const controller = new AbortController()
    apiGet<{ status: string }>('/health/', controller.signal)
      .then((body) => setApiStatus(body.status === 'ok' ? 'ok' : 'down'))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          console.error(error)
          setApiStatus('down')
        }
      })
    return () => controller.abort()
  }, [])

  return (
    <main className="app">
      <h1>Haulcast</h1>
      <p>Weather-aware truck routing</p>
      <p className={`api-status api-status--${apiStatus}`}>API: {apiStatus}</p>
    </main>
  )
}

export default App
