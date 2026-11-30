
import { useEffect, useRef, useState } from 'react'
import L from 'leaflet'
import Panels from './Panels.jsx'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell
} from 'recharts'

const COLOR = {
  Low: '#34d399',
  Moderate: '#fbbf24',
  High: '#fb923c',
  Critical: '#f43f5e'
}

const ICON = {
  Hospital: '🏥',
  School: '🏫',
  Shelter: '⛺',
  Commercial: '🏬',
  Residential: '🏠'
}

const get = u => fetch(u).then(r => r.json())

const getWeatherLabel = code => {
  const labels = {
    0: 'Clear sky',
    1: 'Mainly clear',
    2: 'Partly cloudy',
    3: 'Overcast',
    45: 'Fog',
    48: 'Depositing rime fog',
    51: 'Light drizzle',
    53: 'Moderate drizzle',
    55: 'Dense drizzle',
    61: 'Slight rain',
    63: 'Moderate rain',
    65: 'Heavy rain',
    71: 'Slight snow',
    73: 'Moderate snow',
    75: 'Heavy snow',
    80: 'Slight rain showers',
    81: 'Moderate rain showers',
    82: 'Violent rain showers',
    95: 'Thunderstorm',
    96: 'Thunderstorm with hail',
    99: 'Heavy thunderstorm with hail'
  }

  return labels[code] || 'Unknown weather'
}

export default function App() {
  const [rain, setRain] = useState(0)
  const [zones, setZones] = useState([])
  const [bld, setBld] = useState([])
  const [alerts, setAlerts] = useState([])
  const [dash, setDash] = useState({})
  const [msg, setMsg] = useState('')

  // Visitor location and weather
  const [userLocation, setUserLocation] = useState(null)
  const [weather, setWeather] = useState(null)
  const [locationStatus, setLocationStatus] = useState(
    'Location not detected yet'
  )
  const [weatherStatus, setWeatherStatus] = useState(
    'Waiting for location'
  )

  const userMarker = useRef(null)
  const mapRef = useRef(null)
  const layer = useRef(null)

  // Load existing FloodSense data
  const load = async () => {
    setZones(await get('/api/zones'))
    setBld(await get('/api/buildings'))
    setAlerts(await get('/api/alerts'))
    setDash(await get('/api/dashboard'))
  }

  // Detect visitor's current location
  const detectLocation = () => {
    if (!navigator.geolocation) {
      setLocationStatus('GPS is not supported by this browser')
      return
    }

    setLocationStatus('Requesting GPS permission...')

    navigator.geolocation.getCurrentPosition(
      position => {
        const location = {
          lat: position.coords.latitude,
          lon: position.coords.longitude
        }

        setUserLocation(location)
        setLocationStatus('Location detected successfully')
      },
      error => {
        setLocationStatus(
          error.code === 1
            ? 'Location permission denied. Allow location in browser settings.'
            : 'Unable to detect location. Try again.'
        )
      },
      {
        enableHighAccuracy: true,
        timeout: 15000,
        maximumAge: 60000
      }
    )
  }

  // Fetch weather based on visitor's GPS coordinates
  useEffect(() => {
    if (!userLocation) return

    let active = true

    const fetchWeather = async () => {
      try {
        setWeatherStatus('Fetching local weather...')

        const url =
          `https://api.open-meteo.com/v1/forecast?latitude=${userLocation.lat}` +
          `&longitude=${userLocation.lon}` +
          '&current=temperature_2m,relative_humidity_2m,precipitation,rain,wind_speed_10m,weather_code' +
          '&timezone=auto'

        const response = await fetch(url)

        if (!response.ok) {
          throw new Error('Weather API request failed')
        }

        const data = await response.json()

        if (!active) return

        setWeather(data.current)
        setWeatherStatus('Weather updated successfully')
      } catch (error) {
        if (active) {
          setWeatherStatus('Unable to fetch weather. Try again.')
        }
      }
    }

    fetchWeather()

    const timer = setInterval(
      fetchWeather,
      15 * 60 * 1000
    )

    return () => {
      active = false
      clearInterval(timer)
    }
  }, [userLocation])

  // Initialize existing Leaflet map
  useEffect(() => {
    load()

    const m = L.map('map').setView(
      [12.975, 77.592],
      13
    )

    L.tileLayer(
  'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
  {
    attribution: '&copy; OpenStreetMap contributors',
    maxZoom: 19
  }
).addTo(m)

    layer.current = L.layerGroup().addTo(m)
    mapRef.current = m

    return () => {
      m.remove()
      mapRef.current = null
      layer.current = null
    }
  }, [])

  // Display existing simulated flood zones
  useEffect(() => {
    if (!layer.current) return

    layer.current.clearLayers()

    zones.forEach(z => {
      L.circle(
        [z.lat, z.lon],
        {
          radius: 450,
          color: COLOR[z.level],
          weight: 2,
          fillOpacity: 0.4
        }
      )
        .bindPopup(
          `<b>${z.name}</b><br>${z.level} risk · score ${z.score}`
        )
        .addTo(layer.current)
    })
  }, [zones])

  // Display visitor GPS location on map
  useEffect(() => {
    if (!mapRef.current || !userLocation) return

    if (userMarker.current) {
      userMarker.current.remove()
    }

    userMarker.current = L.marker([
      userLocation.lat,
      userLocation.lon
    ])
      .addTo(mapRef.current)
      .bindPopup('Your current location')
      .openPopup()

    mapRef.current.setView(
      [
        userLocation.lat,
        userLocation.lon
      ],
      13
    )
  }, [userLocation])

  // Existing rainfall simulator
  const apply = async () => {
    const r = await fetch('/api/rainfall', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: 'Bearer ' + (window.FS_TOKEN || '')
      },
      body: JSON.stringify({
        intensity: +rain
      })
    })

    setMsg(
      r.ok
        ? 'Reading applied'
        : r.status === 401
          ? 'Login as weather/city officer below to apply'
          : 'Not allowed'
    )

    load()
  }

  const atRisk = bld.filter(
    b => ['High', 'Critical'].includes(b.level)
  )

  const lvl =
    rain >= 75
      ? 'Critical'
      : rain >= 50
        ? 'High'
        : rain >= 25
          ? 'Moderate'
          : 'Low'

  const sorted = [...zones].sort(
    (a, b) => b.score - a.score
  )

  const Stat = (ic, v, l) => (
    <div className="card stat">
      <div className="ic">{ic}</div>
      <div>
        <b>{v ?? '–'}</b>
        <small>{l}</small>
      </div>
    </div>
  )

  return (
    <>
      <div className="hero">
        <div className="in">
          <div className="logo">
            <span className="ic">🌊</span>
            <div>
              <h1>FloodSense</h1>
              <small>
                Urban Flood Prediction &amp; Emergency Intelligence
              </small>
            </div>
          </div>

          <div className="live">
            <i />
            Live · simulated estimates
          </div>
        </div>

        <svg
          className="wave"
          viewBox="0 0 1200 34"
          preserveAspectRatio="none"
        >
          <path
            d="M0 17 Q150 0 300 17 T600 17 T900 17 T1200 17 V34 H0Z"
            fill="#06121f"
          />
        </svg>
      </div>

      <div className="wrap">

        {/* Visitor location and weather */}
        <div className="card" style={{ marginBottom: 12 }}>
          <h3>📍 Your Location &amp; Local Weather</h3>

          <div className="row">
            <span>{locationStatus}</span>

            <button
              className="pri"
              onClick={detectLocation}
            >
              Detect My Location
            </button>
          </div>

          {userLocation && (
            <div style={{ marginTop: 10 }}>
              <small>
                Latitude: {userLocation.lat.toFixed(4)}
                {' | '}
                Longitude: {userLocation.lon.toFixed(4)}
              </small>
            </div>
          )}

          <p>{weatherStatus}</p>

          {weather && (
            <>
              <div className="stats">
                {Stat(
                  '🌡️',
                  `${weather.temperature_2m} °C`,
                  'Temperature'
                )}

                {Stat(
                  '💧',
                  `${weather.relative_humidity_2m}%`,
                  'Humidity'
                )}

                {Stat(
                  '🌧️',
                  `${weather.rain} mm`,
                  'Current rain'
                )}

                {Stat(
                  '💨',
                  `${weather.wind_speed_10m} km/h`,
                  'Wind speed'
                )}
              </div>

              <div style={{ marginTop: 12 }}>
                <b>
                  Weather condition:{' '}
                  {getWeatherLabel(weather.weather_code)}
                </b>

                <p>
                  Weather time: {weather.time}
                </p>
              </div>
            </>
          )}

          <small>
            Weather information is provided by Open-Meteo forecast data.
            It is not a ground-based flood sensor reading or a validated
            flood prediction.
          </small>
        </div>

        {/* Existing dashboard statistics */}
        <div className="stats">
          {Stat('🌧️', dash.rain_now, 'Rain now (mm/hr)')}
          {Stat('💧', dash.rain_total, 'Accumulated (mm)')}
          {Stat('⚠️', dash.zones_high, 'High-risk zones')}
          {Stat('🏢', dash.buildings_at_risk, 'Buildings at risk')}
        </div>

        <div className="grid">
          <div className="card">
            <h3>🗺️ Intelligence Map</h3>

            <div id="map" />

            <div className="legend">
              {Object.keys(COLOR).map(k => (
                <span
                  key={k}
                  style={{ '--c': COLOR[k] }}
                >
                  {k}
                </span>
              ))}
            </div>
          </div>

          <div className="col">
            <div className={'card ' + lvl}>
              <h3>🌦️ Rainfall simulator</h3>

              <div className="gauge">
                {rain} <small>mm/hr</small>
              </div>

              <input
                type="range"
                min="0"
                max="150"
                value={rain}
                onChange={e => setRain(e.target.value)}
              />

              <div className="row">
                <span className={'badge ' + lvl}>
                  {lvl} intensity
                </span>

                <button
                  className="pri"
                  onClick={apply}
                >
                  Apply reading
                </button>
              </div>

              <small>
                {msg || 'Officer login required to apply'}
              </small>
            </div>

            <div className="card">
              <h3>📊 Zone risk (Bengaluru demo data)</h3>

              {sorted.map(z => (
                <div
                  key={z.id}
                  className={'zone ' + z.level}
                >
                  <div className="t">
                    <span>{z.name}</span>

                    <span className={'badge ' + z.level}>
                      {z.level} · {z.score}
                    </span>
                  </div>

                  <div className="bar">
                    <i
                      style={{
                        width: z.score + '%'
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="two">
          <div className="card">
            <h3>🏥 Vulnerable buildings (demo data)</h3>

            {!atRisk.length && (
              <div className="empty">
                No buildings at high risk right now.
              </div>
            )}

            {atRisk.map(b => (
              <div className="row" key={b.id}>
                <span>
                  {ICON[b.type] || '🏢'} {b.name}
                  <small> · {b.zone}</small>
                </span>

                <span className={'badge ' + b.level}>
                  {b.level}
                </span>
              </div>
            ))}
          </div>

          <div className="card">
            <h3>🚨 Emergency alerts (demo data)</h3>

            {!alerts.length && (
              <div className="empty">
                No active alerts.
              </div>
            )}

            {alerts.slice(0, 6).map((a, i) => (
              <div className="row" key={i}>
                <span>
                  {a.zone}
                  <small>
                    {' · '}
                    {a.time.slice(11, 16)} UTC
                  </small>
                </span>

                <span className={'badge ' + a.level}>
                  {a.level}
                </span>
              </div>
            ))}

            {zones.length > 0 && (
              <div
                style={{
                  height: 110,
                  marginTop: 8
                }}
              >
                <ResponsiveContainer>
                  <BarChart data={sorted}>
                    <XAxis dataKey="name" hide />

                    <YAxis
                      hide
                      domain={[0, 100]}
                    />

                    <Tooltip />

                    <Bar
                      dataKey="score"
                      radius={4}
                    >
                      {sorted.map((z, i) => (
                        <Cell
                          key={i}
                          fill={COLOR[z.level]}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>

        <div style={{ marginTop: 12 }}>
          <Panels reload={load} />
        </div>

      </div>
    </>
  )
}
