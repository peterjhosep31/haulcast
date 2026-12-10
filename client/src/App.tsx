import { Suspense, lazy, useState } from 'react'
import { Results } from './components/Results'
import { TripForm } from './components/TripForm'
import { useTripPlan } from './hooks/useTripPlan'
import type { CheckpointRef, TripPlan } from './types/trip'

// The map library is large: load it after the form is on screen.
const TripMap = lazy(() => import('./map/TripMap'))

function App() {
  const { status, plan, error, submit } = useTripPlan()

  // Choices belong to one plan: they are dropped when a new plan arrives.
  const [choice, setChoice] = useState<{ plan: TripPlan; id: string } | null>(null)
  const [opened, setOpened] = useState<{ plan: TripPlan; ref: CheckpointRef } | null>(null)

  const defaultId = plan ? (plan.recommendation.route_id ?? plan.routes[0]?.id ?? null) : null
  const selectedId = plan && choice?.plan === plan ? choice.id : defaultId
  const open = plan && opened?.plan === plan ? opened.ref : null

  const selectRoute = (id: string) => {
    if (!plan) return
    setChoice({ plan, id })
    setOpened(null)
  }
  const openCheckpoint = (ref: CheckpointRef | null) => setOpened(plan && ref ? { plan, ref } : null)

  const loading = status === 'loading'

  return (
    <div className="app">
      <aside className="panel">
        <header className="panel__header">
          <h1>Haulcast</h1>
          <p>Weather-aware truck routing</p>
        </header>

        <TripForm loading={loading} serverError={error} onSubmit={submit} />

        <div className="status" role="status" aria-live="polite">
          {loading && 'Planning your trip: finding routes and checking the forecast along each one. This can take up to 10 seconds.'}
        </div>

        {plan && <Results plan={plan} selectedId={selectedId} onSelect={selectRoute} stale={loading} />}
        {!plan && !loading && (
          <p className="empty">
            Enter a trip and Haulcast will compare three truck routes by weather risk and travel time.
          </p>
        )}
      </aside>

      <main className="stage" aria-label="Map">
        <Suspense fallback={<div className="map map--loading">Loading map…</div>}>
          <TripMap
            plan={plan}
            selectedId={selectedId}
            onSelectRoute={selectRoute}
            open={open}
            onOpenCheckpoint={openCheckpoint}
          />
        </Suspense>
      </main>
    </div>
  )
}

export default App
