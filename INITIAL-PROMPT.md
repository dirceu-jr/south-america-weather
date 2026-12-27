
# Weather Lite

Weather Lite will fetch weather data from South America using Copernicus (ECMWF IFS) for rain/precipitation, wind and temperature forecast and plot them on a map (Leaflet) with Uber H3.

In the user-interface we will focus in low network usage and fast loading times.

The project will be devlivered as a web application (HTML, CSS, JavaScript, Python backend). Deployment will be made on Cloudflare Workers & Pages. Backend could use GitHub Actions to fetch data from ECMWF/Copernicus and store it in a way that can be used by the frontend. Data should be updated daily.

There could be API endpoints in Cloudflare Workers (Python, without FastAPI) or data could be directly served from Cloudflare R2.

# Future

- WeatherNext 3 (https://deepmind.google/science/weathernext/)
- Forecast -> Nowcast
