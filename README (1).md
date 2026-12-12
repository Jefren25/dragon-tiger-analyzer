# Dragon vs Tiger Telegram Analyzer

A Telegram bot that imports Dragon/Tiger/Tie outcomes from an **authorized provider API** and reports descriptive frequencies.

## Important: feed connection is not preconfigured

You must have permission to use a provider's API and obtain:
- API endpoint URL
- API key/token, if required
- Confirmation of the response format

The adapter currently accepts JSON shaped like either:

```json
{
  "results": [
    {"id": "round-123", "result": "Dragon", "timestamp": "2026-12-13T00:00:00Z"},
    {"id": "round-124", "result": "Tiger", "timestamp": "2026-12-13T00:00:30Z"}
  ]
}
```

A top-level array is also accepted. Result values can be `Dragon`/`D`, `Tiger`/`T`, or `Tie`/`X`/`Draw`. If your provider uses a different format or authentication method, its API documentation is needed to adapt the connector. Do not use private endpoints or scrape a casino site without authorization.

## Deploy on Render using Android

1. Download and extract this ZIP on your phone. If extraction is difficult, use the file manager's **Extract** option, or upload the ZIP to a GitHub repository using the GitHub mobile website.
2. Create a new GitHub repository and upload `main.py`, `requirements.txt`, `render.yaml`, and `.env.example` (do not upload real tokens).
3. In Render, choose **New + → Blueprint**, connect that GitHub repository, and deploy the Blueprint.
4. Open the Render service → **Environment**. Add:
   - `TELEGRAM_BOT_TOKEN`: token from BotFather
   - `AUTHORIZED_FEED_URL`: the provider's authorized API endpoint
   - `AUTHORIZED_FEED_API_KEY`: provider key, if required
5. Save changes and redeploy. Check Render logs for `authorized-feed-poller` and errors.
6. Open your Telegram bot and send `/start`, then `/feed`, `/history`, `/stats`.

## Commands

- `/start` — menu
- `/analyze` — last 100 imported outcomes
- `/stats` — up to 500 imported outcomes
- `/history` — latest 15 outcomes
- `/feed` — feed configuration status

## Notes

- This is a statistical history analyzer, not a winning predictor.
- Results are held in process memory and will reset when the Render worker restarts. Persistent storage can be added later.
- The feed poller assumes the provider returns recent results and stable unique round IDs. It deduplicates by `id`/`round_id`.
- Never share your BotFather token or provider API key in chat or public GitHub repositories.
