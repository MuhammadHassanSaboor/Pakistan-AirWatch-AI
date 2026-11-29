# Deployment — Oracle Cloud Always Free

How the dashboard goes from this repository onto the public internet.
Every command here is meant to be run exactly as written. Where a step
is a common place to get stuck, it says so.

## What gets deployed

Two containers:

| Container | What it does | Reachable from |
|---|---|---|
| `web` | nginx serving the built React app, and proxying the API | the internet, port 80 |
| `api` | gunicorn + Flask, the PM2.5 model | **only** from `web` |

The API is deliberately not published to the host. The only door into
the machine is port 80 on nginx.

**The production stack holds no secrets.** The model is read from a
file, and Open-Meteo needs no key, so there is nothing on the server
worth stealing. Postgres, MLflow and Airflow are training-time
concerns and are not deployed — the serving code does not import them.

Monitoring (Prometheus and Grafana) is optional and bound to
localhost, reached over an SSH tunnel rather than opened to the world.

---

## Step 1 — Create the server

In the Oracle Cloud console: **Menu → Compute → Instances → Create
instance**.

| Setting | Value |
|---|---|
| Name | `airwatch` |
| Image | **Ubuntu 22.04** (Canonical Ubuntu) |
| Shape | **VM.Standard.A1.Flex** — Ampere, **4 OCPU, 24 GB RAM** |
| Boot volume | 50 GB (the default) is plenty |
| SSH keys | **Generate a key pair** and *download the private key* |

Keep the downloaded private key safe; it cannot be downloaded twice.
Note the **public IP address** shown once the instance is running.

> **If it says "Out of host capacity"** — this is the single most
> common obstacle on the free tier, not a mistake you made. Oracle
> runs out of free ARM capacity in popular regions. Options, in order
> of effort: try a different **availability domain** in the same
> region; retry at a quieter hour; or upgrade the account to
> Pay As You Go, which keeps the Always Free resources free but gives
> access to capacity. If none works, the fallback is two
> `VM.Standard.E2.1.Micro` instances (1 GB RAM each) — the API fits in
> one, but it will be slow.

## Step 2 — Open port 80, in **both** places

This is where most Oracle deployments stall. There are two separate
firewalls and opening one is not enough.

**2a. The cloud firewall.** Instance page → **Primary VNIC** →
**Subnet** → **Security List** → **Add Ingress Rule**:

| Field | Value |
|---|---|
| Source CIDR | `0.0.0.0/0` |
| IP Protocol | TCP |
| Destination Port Range | `80` |

**2b. The firewall inside the machine.** Oracle's Ubuntu images ship
with iptables rules that drop everything except SSH. SSH in first:

```bash
ssh -i /path/to/your-private-key ubuntu@YOUR_PUBLIC_IP
```

then:

```bash
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
sudo netfilter-persistent save
```

Without 2b the site is unreachable even though the cloud rule looks
correct — the connection simply times out, which reads like a wrong IP
address rather than a firewall.

## Step 3 — Install Docker

On the server:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
     -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) \
signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io \
     docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker ubuntu
```

Log out and back in so the group change takes effect, then check:

```bash
docker run --rm hello-world
```

## Step 4 — Get the code

```bash
git clone https://github.com/MuhammadHassanSaboor/Pakistan-AirWatch-AI.git
cd Pakistan-AirWatch-AI
```

## Step 5 — Copy the model and the fallback data

Neither is in git: the model is a build artifact and the dataset is
versioned in DVC. Copy them **from your laptop**, in a terminal on
your own machine, not on the server:

```bash
cd "<your project folder>"

scp -i /path/to/your-private-key -r \
    models/production \
    ubuntu@YOUR_PUBLIC_IP:~/Pakistan-AirWatch-AI/models/

scp -i /path/to/your-private-key \
    data/raw/airquality_hourly.parquet \
    ubuntu@YOUR_PUBLIC_IP:~/Pakistan-AirWatch-AI/data/raw/
```

That is about 103 MB. `mkdir -p models data/raw` on the server first
if `scp` complains the directory does not exist.

> `dvc pull` would also work, but it needs a DagsHub token on a public
> server. Copying the two files directly keeps production free of
> credentials, which is worth the extra minute.

## Step 6 — Build and start

```bash
cd ~/Pakistan-AirWatch-AI
docker compose -f docker-compose.prod.yml up -d --build
```

The first build takes roughly 5–10 minutes: it compiles Python wheels
and runs `npm ci`. Then:

```bash
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f api
```

Wait for `Model ready: pm25-forecaster v2 (xgboost) from local`.

## Step 7 — Check it works

On the server:

```bash
curl -s localhost/health
curl -s localhost/model-info | head -c 300
```

Then from your own browser:

```
http://YOUR_PUBLIC_IP/
```

The dashboard should load and the map should fill with cities. The
first forecast after a restart takes up to a minute, because the API
fetches current weather for all 134 cities before it can predict.

---

## Updating after a merge

```bash
cd ~/Pakistan-AirWatch-AI
git pull
docker compose -f docker-compose.prod.yml up -d --build
```

## Deploying a newly promoted model

The model is mounted, not baked into the image, so this needs no
rebuild. On your laptop:

```bash
python -m src.models.registry export-production
scp -i /path/to/key -r models/production \
    ubuntu@YOUR_PUBLIC_IP:~/Pakistan-AirWatch-AI/models/
```

then on the server:

```bash
docker compose -f docker-compose.prod.yml restart api
```

## Rolling back

```bash
python -m src.models.registry rollback
python -m src.models.registry export-production
# copy and restart as above
```

## Optional — monitoring over an SSH tunnel

```bash
# on the server
echo "GRAFANA_PASSWORD=<pick-a-strong-one>" >> .env
docker compose -f docker-compose.prod.yml --profile monitoring up -d

# from your laptop
ssh -i /path/to/key -L 3001:localhost:3001 -L 9090:localhost:9090 \
    ubuntu@YOUR_PUBLIC_IP
```

Then open `http://localhost:3001` on your own machine. The ports are
never exposed publicly, so a weak Grafana password cannot be attacked
from the internet.

---

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Browser times out, no error page | The in-machine firewall. Run step 2b. This is nearly always it |
| "Out of host capacity" when creating | Free ARM capacity is exhausted in that availability domain. See the note in step 1 |
| `permission denied` from docker | The group change needs a fresh login. Log out and back in |
| API logs `No local dataset` | `airquality_hourly.parquet` was not copied. Redo step 5 |
| API logs `Model not found` | `models/production` was not copied, or landed one level too deep. It must be `~/Pakistan-AirWatch-AI/models/production/model.pkl` |
| Dashboard loads, map empty | Normal for the first minute after a restart. If it persists, check `docker compose -f docker-compose.prod.yml logs api` for Open-Meteo rate limiting |
| Build killed during `npm ci` | Only on the 1 GB micro shape. Build the frontend elsewhere, or use the A1 shape |

## Not done here

**There is no HTTPS.** The site is served over plain HTTP on an IP
address. Adding TLS needs a domain name pointing at the instance;
with one, Caddy or certbot issues a certificate in a couple of
minutes. Until then, treat the deployment as a demonstration rather
than something to send real users to — the traffic is unencrypted and
browsers will mark it "Not secure".
