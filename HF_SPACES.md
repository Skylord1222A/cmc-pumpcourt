# Deploying PumpCourt on Hugging Face Spaces (Docker, free)

Hugging Face Spaces can run this repo as-is: the `Dockerfile` builds
`python:3.12-slim`, copies the repo, runs `python app.py` on port 7860, and
the server binds `0.0.0.0` and honours `$PORT` (HF sets `PORT=7860`). The
`README.md` front matter declares `sdk: docker` and `app_port: 7860`, so the
Space stays a Docker Space after you push.

## 1. Create the Space

1. Create a free account at https://huggingface.co/join (no card required).
2. Go to https://huggingface.co/new-space.
3. Name it (e.g. `pumpcourt`), choose **Docker** as the SDK and **Blank**
   as the template, keep the hardware on **CPU basic (free)**, and create it.

## 2. Push this repo to the Space

The Space is its own git repository. From your local clone:

```bash
# one-time: add the Space as a remote (use your username and Space name)
git remote add space https://huggingface.co/spaces/<username>/<space-name>

# push main
git push space main:main
```

The push asks for your HF username and a **write access token**
(Settings → Access Tokens → New token, type "Write"). Treat that token like a
password: it is only entered in git's prompt, never committed to any file.

## 3. Add the API keys as Space secrets

In the Space page: **Settings → Variables and secrets → New secret**.

- `CMC_API_KEY` = your free CoinMarketCap Basic key
- `GEMINI_API_KEY` = your Google AI Studio key (optional; without it the app
  labels the verdict "deterministic" instead of Gemini)

Never put the keys in the repo, the Dockerfile, or a committed `.env`. The app
only reads them from the environment, and the frontend never sees them.

## 4. Build and open

The Space rebuilds automatically after the push and on every later push.
Watch the **Logs** tab until it shows
`CMC key set: True | Gemini key set: True`, then open:

```
https://huggingface.co/spaces/<username>/<space-name>
```

The app itself runs in the embedded iframe (direct URL:
`https://<username>-<space-name>.hf.space`). Untick "Use mock data", check a
token, and confirm the judge line says "Judged by Gemini".

## Free-tier notes

- Spaces sleep after a period of inactivity; the first load afterwards takes
  roughly 30–60 seconds to wake. Later loads are fast.
- CPU basic is free with no card; the app needs no GPU and no build steps
  beyond the Docker build.
- Updating the Space: push to the `space` remote again (`git push space
  main:main`). Repo changes you make on GitHub must be pushed to the Space
  remote separately — the two repositories are independent.
- CMC's free API key has rate limits; heavy use will show the API error on
  screen honestly.
