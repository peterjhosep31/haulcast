import { Suspense, lazy, useRef, useState } from 'react'
import { MapBoundary } from './components/MapBoundary'
import { PlanStatus } from './components/PlanStatus'
import { PreviewCard } from './components/PreviewCard'
import { LangToggle } from './components/LangToggle'
import { t, useLang } from './i18n'
import { ThemeToggle } from './components/ThemeToggle'
import { Results } from './components/Results'
import { TripForm, type TripFormHandle } from './components/TripForm'
import { useHeatmap } from './hooks/useHeatmap'
import { useMyLocation } from './hooks/useMyLocation'
import { useMapPicker } from './hooks/useMapPicker'
import { useServerStatus } from './hooks/useServerStatus'
import { useTheme } from './hooks/useTheme'
import { useTripPlan } from './hooks/useTripPlan'
import type { CheckpointRef, Pins, TripPlan, TripRequest } from './types/trip'

// The map library is large: load it after the form is on screen.
const TripMap = lazy(() => import('./map/TripMap'))

function App() {
  const server = useServerStatus()
  useLang() // draws the whole page again when the language changes
  const [theme, toggleTheme] = useTheme()
  const { status, plan: lastPlan, preview, error, request, submit, cancel } = useTripPlan(server)

  // A new trip's first route replaces the previous plan on screen as soon as it arrives.
  const plan = preview ? null : lastPlan
  const heatmap = useHeatmap(plan)

  // Choices belong to one plan: they are dropped when a new plan arrives.
  const [choice, setChoice] = useState<{ plan: TripPlan; id: string } | null>(null)
  const [opened, setOpened] = useState<{ plan: TripPlan; ref: CheckpointRef } | null>(null)
  // The plan whose form the driver reopened with "Edit trip".
  const [editing, setEditing] = useState<TripPlan | null>(null)
  // The ends of the trip can be picked on the map: the form is what a click fills in.
  const formRef = useRef<TripFormHandle>(null)
  const picker = useMapPicker(formRef)
  const myLocation = useMyLocation(formRef)
  const [pins, setPins] = useState<Pins>({ origin: null, destination: null })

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
  const submitTrip = (trip: TripRequest) => {
    picker.cancel()
    return submit(trip)
  }
  // Once a plan is on screen the form steps aside so the answer is in view. It stays mounted,
  // so nothing typed is lost, and it comes back for a new trip or when the server refuses one.
  const formFolded = plan !== null && editing !== plan && !loading && !error
  // The same trip again, with the legal rests added to its times or taken out.
  const planWithRests = (include: boolean) => {
    if (request) void submit({ ...request, include_rests: include })
  }
  const editTrip = () => {
    setEditing(plan)
    window.requestAnimationFrame(() => document.getElementById('origin')?.focus())
  }

  return (
    <div className="app">
      <aside className="panel">
        <header className="panel__header">
          <div className="panel__title">
            <h1>Haulcast</h1>
            <p>{t('Weather-aware truck routing')}</p>
          </div>
          <div className="panel__controls">
            <LangToggle />
            <ThemeToggle theme={theme} onToggle={toggleTheme} />
          </div>
        </header>

        <div hidden={formFolded}>
          <TripForm
            ref={formRef}
            loading={loading}
            serverError={error}
            onSubmit={submitTrip}
            picking={picker.target?.field ?? null}
            onPickOnMap={(field, both) => {
              myLocation.cancel()
              picker.start(field, both)
            }}
            onPinsChange={setPins}
            onUseMyLocation={() => {
              picker.cancel()
              myLocation.locate()
            }}
            locating={myLocation.locating}
            locationNote={myLocation.note}
          />
        </div>

        <PlanStatus loading={loading} server={server.status} preview={preview} onCancel={cancel} />

        {preview && <PreviewCard preview={preview} />}
        {plan && (
          <Results
            plan={plan}
            selectedId={selectedId}
            onSelect={selectRoute}
            onOpenCheckpoint={openCheckpoint}
            stale={loading}
            onEdit={formFolded ? editTrip : undefined}
            onRests={planWithRests}
          />
        )}
        {!plan && !preview && !loading && (
          <p className="empty">
            {t('Enter a trip and Haulcast will compare three truck routes by weather risk and travel time.')}
          </p>
        )}
      </aside>

      <main className="stage" aria-label={t('Map')}>
        <MapBoundary>
          <Suspense fallback={<div className="map map--loading">{t('Loading map…')}</div>}>
            <TripMap
              plan={plan}
              preview={preview}
              heatmap={heatmap}
              selectedId={selectedId}
              onSelectRoute={selectRoute}
              open={open}
              onOpenCheckpoint={openCheckpoint}
              picker={picker}
              pins={pins}
              theme={theme}
            />
          </Suspense>
        </MapBoundary>
      </main>
    </div>
  )
}

export default App
