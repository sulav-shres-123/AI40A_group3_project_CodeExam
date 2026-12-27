# Deployment

How to run CodeExam as a real HTTPS website that only people on the same Wi-Fi can open. For
development, `python run.py` is enough (see the [README](../README.md)).

```mermaid
flowchart LR
    U["Phone or laptop<br/>on the same Wi-Fi"] -- "443 HTTPS" --> C[Caddy]
    subgraph L["The server laptop"]
        C -- "127.0.0.1:8000" --> W["Waitress and Flask"]
        W -- "127.0.0.1:3306" --> M[(MySQL)]
        K[Worker] -- "127.0.0.1:3306" --> M
        K -- "127.0.0.1:2358" --> J["Judge0 virtual machine"]
    end
    D["DuckDNS<br/>codeexam.duckdns.org"] -. "gives the laptop's<br/>Wi-Fi address" .-> U
```

Only Caddy listens on the network. Everything else listens on `127.0.0.1`, which other computers
cannot reach.

## Why these tools

| Tool | Job | Why this one |
|---|---|---|
| Waitress | Runs Flask in production | Flask's own server is for development only. Gunicorn doesn't run on Windows |
| Caddy | HTTPS | Gets and renews the certificate by itself |
| DuckDNS | A free name pointing at the laptop | Browsers trust a certificate for a name, not for a private address |
| Let's Encrypt, DNS method | The certificate | The usual method needs the site to be open to the internet. The DNS method doesn't |

## Settings in `.env`

```ini
APP_ENV=production                              # secure cookies, no debug pages, no demo data
APP_BASE_URL=https://codeexam.duckdns.org       # used for links in emails
WEB_PORT=8000
WEB_THREADS=8
DB_POOL_SIZE=8                                  # database connections kept open, one per thread
```

`serve.py` refuses to start unless `APP_ENV=production`.

## Before opening the site to others

1. Change every demo password. They are written in this repository.
2. Bring the database up to date by applying the newest files in `database/patches/`, in date order.
3. Limit MySQL to this computer: `bind-address=127.0.0.1,::1` and
   `mysqlx-bind-address=127.0.0.1,::1` in `my.ini`, then restart MySQL.
4. Allow ports 80 and 443 through the firewall **from the local subnet only**.
5. Stop the laptop from sleeping while it is plugged in. **When it sleeps, the site and the grading
   both stop.** Nothing is lost, and grading continues when it wakes.

## Starting

Start Judge0 first (see [judge0/README.md](../judge0/README.md)), then use three terminals in the
project folder with the virtual environment active:

```powershell
python serve.py                               # 1. the website
python -m worker.run                          # 2. the grading worker
caddy run --config deploy/Caddyfile           # 3. HTTPS (needs DUCKDNS_TOKEN set)
```

## Checking

| Check | Expected |
|---|---|
| `https://codeexam.duckdns.org` on a phone using the same Wi-Fi | The login page, with no certificate warning |
| The same address on mobile data | Does not open |
| `http://` instead of `https://` | Redirects to HTTPS |
| `<laptop address>:3306` or `:8000` from another computer | Refused |
| Submit an answer | A grade within a few seconds |

## Common problems

| Problem | Cause and fix |
|---|---|
| It worked yesterday but not today | The laptop has a new Wi-Fi address. Update it on duckdns.org |
| Opens on the laptop but not on a phone | The firewall, or the Wi-Fi blocks devices from reaching each other, as many college networks do. Use a phone hotspot |
| `502` page | Caddy is running but `serve.py` isn't |
| Submissions stay "queued" | The worker or Judge0 is off. They are graded when it is back |

## Moving to a public server

The same programs run on a Linux server. Point the name at the server's public address, open ports 80
and 443, and run each program as a service. No code changes are needed.
