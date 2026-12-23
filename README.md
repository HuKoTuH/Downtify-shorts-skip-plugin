# Downtify Shorts skip

Companion service for [Downtify](https://github.com/henriquesebastiao/downtify). Downtify has no plugin API, so this service watches its download queue and drops YouTube Shorts before they download.

It does not use track length. A playlist usually gives Downtify a normal `watch?v=` link even when the video is a Short. The service takes the video id and asks YouTube for `https://www.youtube.com/shorts/<id>`:

- HTTP 200 means the video is a Short.
- HTTP 303 to `/watch?v=` means it is an ordinary video.
- Any other answer is left alone, and the job stays in the queue.

A queued Short is removed from the Downtify queue and added to download exclusions, so a playlist watch does not put it back.

This check uses YouTube's current Shorts URL behaviour. YouTube can change that behaviour.

## Run

Create a Downtify user, or use an admin account. Then:

```bash
cp .env.example .env
# set DOWNTIFY_USERNAME and DOWNTIFY_PASSWORD
docker compose up -d --build
```

The compose file joins the external Docker network `downtify_default` and talks to `http://downtify:8000`. Change the network name if your Downtify container uses another one.

| Variable | Meaning |
| --- | --- |
| `DOWNTIFY_URL` | Downtify base URL |
| `DOWNTIFY_USERNAME` | Downtify username |
| `DOWNTIFY_PASSWORD` | Downtify password |
| `DOWNTIFY_TOKEN` | Optional device token instead of username and password |
| `POLL_SECONDS` | Queue poll interval, default 5 |
| `DRY_RUN` | Set to `1` to log Shorts without removing them |

## Limits

- Only jobs still `queued` are removed. A download that has already started is left alone.
- The service needs network access to Downtify and to YouTube.
- It skips Shorts. A short ordinary video that is not a Short is kept.

## Русский

Downtify не умеет подключать плагины. Этот сервис смотрит очередь Downtify и убирает Shorts до скачивания. Длина ролика не используется: сервис берёт id видео и проверяет адрес `https://www.youtube.com/shorts/<id>`. Ответ 200 значит Shorts, ответ 303 на `/watch` значит обычное видео.
