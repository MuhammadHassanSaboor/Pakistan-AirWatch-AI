# Deployment — AWS, step by step

**Written for someone who has never used AWS before.** Every click and
every command is written out. Do them in order and do not skip any,
because some steps exist only to stop you being charged.

Budget: **$100 of credits**, must last **at least 6 weeks**.
Planned spend: **about $28**. The rest is your safety margin.

---

## Part 0 — Read this first (2 minutes)

AWS is not like a free hosting site. It rents you equipment by the
hour and bills whatever you leave switched on, even if nobody visits
your site. Almost everybody who burns credits does it by creating one
expensive thing by accident and forgetting about it.

**The three things that destroy free credits.** Do not create these.
Nothing in this guide needs them:

| Never create this | What it costs | Why people click it |
|---|---|---|
| **NAT Gateway** | ~$32/month | Appears when you make a "custom VPC". We use the default VPC, which is free |
| **Load Balancer** (ALB/ELB) | ~$16/month | Sounds necessary. It is not — we have one server |
| **EKS** (Kubernetes) | ~$73/month just to exist | We have Kubernetes files in the repo. **Do not run them on AWS.** They are for the local minikube demo |

If a screen ever shows a price per hour and you did not expect it,
stop and ask before clicking **Create**.

**What we will actually build:** one small computer (an "EC2
instance"), running your two Docker containers, with one address
people can visit. That is all.

---

## Part 1 — Money protection (do this BEFORE anything else)

Do not skip this. It takes 10 minutes and it is the only thing
standing between you and a surprise bill.

### 1.1 Check you are in the right place

Go to **https://console.aws.amazon.com**. Sign in with
`hassansaboor6464@gmail.com`.

> Note: AWS has no "projects" — that is Google Cloud. AWS has one
> *account*. If you renamed something, you renamed your **account
> alias**, which is harmless. If the page you used does not look like
> `console.aws.amazon.com`, stop and check you signed up with AWS and
> not another provider.

### 1.2 Confirm your credits exist

1. Click your **account name**, top right → **Billing and Cost
   Management**
2. In the left menu click **Credits**
3. You should see your **$100** and an **expiry date**. Write that
   date down.

If you see no credits, everything below still works, but you will be
paying real money — stop and sort the credits out first.

### 1.3 Turn on billing alerts

1. Still in **Billing and Cost Management** → left menu →
   **Billing preferences**
2. Click **Edit** in the *Alert preferences* box
3. Tick **Receive AWS Free Tier alerts**
4. Tick **Receive CloudWatch billing alerts**
5. Put `hassansaboor6464@gmail.com` in the email box
6. **Save preferences**

### 1.4 Create a budget that emails you

1. Left menu → **Budgets** → **Create budget**
2. Choose **Customize (advanced)**
3. Budget type: **Cost budget** → **Next**
4. Fill in:
   - Budget name: `airwatch-monthly`
   - Period: **Monthly**
   - Budget renewal type: **Recurring budget**
   - Budgeting method: **Fixed**
   - Enter budgeted amount: **`25`**
5. **Next**, then **Add an alert threshold**. Create **three** alerts,
   clicking *Add an alert threshold* again between each:

| Alert | Threshold | Trigger | Email |
|---|---|---|---|
| 1 | **50**% of budgeted amount | Actual | your email |
| 2 | **80**% of budgeted amount | Actual | your email |
| 3 | **100**% of budgeted amount | **Forecasted** | your email |

6. **Next** → **Create budget**

Alert 3 is the important one: *Forecasted* warns you based on where
your spending is heading, so you hear about a mistake within hours
instead of at the end of the month.

### 1.5 Create a second, tiny budget as a tripwire

Repeat 1.4 once more with:

- Budget name: `airwatch-tripwire`
- Amount: **`5`**
- One alert: **100% of Actual**

This one fires in the first day or two of normal running. That is
intentional — it proves your alert emails actually arrive. If you
never get an email from this budget, your alerts are broken and you
must fix them before relying on the others.

### 1.6 Check the email

Go to your inbox and confirm any **AWS Notification** subscription
emails. Unconfirmed alerts never arrive.

---

## Part 2 — Pick your region

A region is the city your server physically lives in.

1. Top right of the console, next to your account name, there is a
   region dropdown (it probably says *N. Virginia*)
2. Choose **Asia Pacific (Mumbai) ap-south-1**

Why Mumbai: it is the closest region to Pakistan, so the dashboard
loads noticeably faster for you and your teacher. It costs a little
more than Virginia — around a dollar or two over six weeks — which is
worth it.

> **From now on, always check this dropdown says Mumbai before you do
> anything.** Resources are invisible from other regions, and the most
> common beginner panic is "my server disappeared" when it is simply
> in a different region.

---

## Part 3 — Create the login key

This is the password file for your server. You get **one** chance to
download it.

1. In the search bar at the top, type **EC2** and open it
2. Left menu → **Network & Security** → **Key Pairs**
3. **Create key pair**
   - Name: `airwatch-key`
   - Key pair type: **RSA**
   - Private key file format: **.pem**
4. **Create key pair** — the file downloads automatically

Move it somewhere you will not lose it, and lock its permissions.
On **Windows (Git Bash)**:

```bash
mkdir -p ~/.ssh
mv ~/Downloads/airwatch-key.pem ~/.ssh/
chmod 400 ~/.ssh/airwatch-key.pem
```

If you lose this file you cannot log in and will have to rebuild the
server from scratch.

---

## Part 4 — Create the server

1. EC2 → left menu → **Instances** → orange **Launch instances**

### 4.1 Name

- Name: `airwatch-server`

### 4.2 Operating system

- Click **Ubuntu**
- Make sure the box shows **Ubuntu Server 24.04 LTS**
- **Architecture**: change the dropdown to **64-bit (Arm)**

> Arm matters. The next step only offers the cheap `t4g` machines if
> the architecture is Arm. Our Docker images build on Arm — that was
> checked before writing this.

### 4.3 Instance type

- Click the **Instance type** dropdown
- Choose **t4g.small** (2 vCPU, 2 GiB memory)

This costs roughly **$0.017 per hour**, about **$12 per month**.

> If `t4g.small` is missing, your architecture is still 64-bit (x86).
> Go back to 4.2.

### 4.4 Key pair

- **Key pair name**: select **airwatch-key**

### 4.5 Network settings — read carefully

Click **Edit** on the Network settings box.

- **VPC**: leave whatever is already selected — it says **(default)**.
  **Do not create a new VPC.** That is the path to a NAT Gateway.
- **Auto-assign public IP**: **Enable**
- **Firewall (security groups)**: **Create security group**
  - Security group name: `airwatch-sg`

Now set **exactly two** rules:

| Rule | Type | Source type | Source | Meaning |
|---|---|---|---|---|
| 1 | **SSH** | **My IP** | (fills automatically) | only you can log in |
| 2 | **HTTP** | **Anywhere** | `0.0.0.0/0` | the public can see the site |

Click **Add security group rule** to add the second one.

> **Do not set SSH to Anywhere.** A server with SSH open to the whole
> internet is attacked within minutes. If your home IP changes later
> you can edit this rule in one click.

### 4.6 Storage

- Change **8 GiB** to **30 GiB**
- Volume type: **gp3**

30 GB is the largest size that stays within the free storage
allowance, and Docker images need more than 8 GB.

### 4.7 Launch

- Right-hand panel: **Number of instances** must be **1**
- Click **Launch instance**
- Click **View all instances**

Wait until **Instance state** is *Running* and both status checks say
*2/2 checks passed*. This takes about two minutes.

### 4.8 Write down the address

Click your instance. Copy the **Public IPv4 address** (looks like
`13.233.x.x`). You will use it many times. Call it `YOUR_IP` below.

> This address changes if you ever **stop** and **start** the
> instance. There is a way to pin it (an Elastic IP), but it costs the
> same as using the automatic one and adds a trap: an Elastic IP that
> is not attached to a running server is billed at about $3.60/month
> forever. For six weeks, just use the automatic address and leave the
> server running.

---

## Part 5 — Log in to the server

In **Git Bash** on your laptop:

```bash
ssh -i ~/.ssh/airwatch-key.pem ubuntu@YOUR_IP
```

Type `yes` when it asks about authenticity. Your prompt should change
to something like `ubuntu@ip-172-31-x-x:~$`. **You are now typing on
the server, not your laptop.**

> **Stuck here?** If it hangs with no response, your SSH rule has the
> wrong IP — your internet address changed. Fix: EC2 → Security Groups
> → `airwatch-sg` → Inbound rules → Edit → set SSH source to **My IP**
> again → Save.

---

## Part 6 — Prepare the server

Everything in this part runs **on the server** (the prompt says
`ubuntu@...`).

### 6.1 Add swap memory

The machine has 2 GB of memory. Building the React app briefly needs
more than that, and without swap the build is killed with a confusing
"process killed" message.

```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
free -h
```

The last command should show a `Swap:` line with `2.0Gi`.

### 6.2 Update the system

```bash
sudo apt-get update && sudo apt-get upgrade -y
```

If a purple screen appears asking about restarting services, press
**Tab** then **Enter** to accept.

### 6.3 Install Docker

Copy this whole block at once:

```bash
sudo apt-get install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
     -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) \
signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu \
$(. /etc/os-release && echo $VERSION_CODENAME) stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io \
     docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker ubuntu
```

Now **log out and back in** so the permission change applies:

```bash
exit
```

then from your laptop again:

```bash
ssh -i ~/.ssh/airwatch-key.pem ubuntu@YOUR_IP
docker run --rm hello-world
```

You should see *Hello from Docker!*. If you instead see *permission
denied*, you did not log out and back in.

---

## Part 7 — Put the project on the server

### 7.1 Get the code (on the server)

```bash
git clone https://github.com/MuhammadHassanSaboor/Pakistan-AirWatch-AI.git
cd Pakistan-AirWatch-AI
mkdir -p models data/raw
```

### 7.2 Copy the model and the data (on your LAPTOP)

Open a **new** Git Bash window — this runs on your laptop, not the
server.

```bash
cd "c:/Users/hp/Dropbox/PC (2)/Desktop/One Drive Folder/OneDrive/Projects/Pakistan-AirWatch-AI"

scp -i ~/.ssh/airwatch-key.pem -r \
    models/production \
    ubuntu@YOUR_IP:~/Pakistan-AirWatch-AI/models/

scp -i ~/.ssh/airwatch-key.pem \
    data/raw/airquality_hourly.parquet \
    ubuntu@YOUR_IP:~/Pakistan-AirWatch-AI/data/raw/
```

That is about 103 MB and takes a few minutes.

**Why copy instead of `dvc pull`:** `dvc pull` would need your DagsHub
password stored on a public server. Copying the two files keeps the
server free of passwords entirely.

### 7.3 Check they arrived (on the server)

```bash
ls -la ~/Pakistan-AirWatch-AI/models/production/model.pkl
ls -lh ~/Pakistan-AirWatch-AI/data/raw/airquality_hourly.parquet
```

Both must exist. The parquet should be about **89M**.

---

## Part 8 — Start the app

On the server:

```bash
cd ~/Pakistan-AirWatch-AI
docker compose -f docker-compose.prod.yml up -d --build
```

**This takes 10–15 minutes the first time.** It installs Python
packages and builds the React app. It is normal for it to look stuck
during `npm ci`.

When it finishes:

```bash
docker compose -f docker-compose.prod.yml ps
```

Both `airwatch-api` and `airwatch-web` should say **Up**.

Watch the API start:

```bash
docker compose -f docker-compose.prod.yml logs -f api
```

Wait for the line:

```
Model ready: pm25-forecaster v2 (xgboost) from local
```

Press **Ctrl+C** to stop watching (this does not stop the app).

---

## Part 9 — Check it works

On the server:

```bash
curl -s localhost/health
```

Expect `{"status":"healthy",...}`.

Then on your own computer, open a browser:

```
http://YOUR_IP/
```

The dashboard should appear. **The map takes up to a minute to fill
on the very first visit** — the API is fetching live weather for all
134 cities before it can forecast. That is normal once, not every
time.

**Your project is now live on the internet.** Send that link to your
teacher.

---

## Part 10 — Keeping costs under control

### 10.1 What you are spending

| Item | Per month | 6 weeks |
|---|---|---|
| t4g.small instance | ~$12.30 | ~$18.50 |
| 30 GB gp3 storage | ~$2.40 | ~$3.60 |
| Public IPv4 address | ~$3.60 | ~$5.40 |
| Data transfer out | $0 (100 GB/month free) | $0 |
| **Total** | **~$18.30** | **~$27.50** |

Against $100 of credits, that leaves roughly **$72 spare**. You can
comfortably run this for five months if you need to.

### 10.2 Check your spending every few days

1. **Billing and Cost Management** → **Cost Explorer**
2. Look at *Daily* costs

A normal day is **$0.55–$0.65**. If you ever see a day above **$2**,
something is running that should not be. Go to Part 10.4 immediately.

Also check **Billing → Credits** weekly to watch the remaining
balance.

### 10.3 Saving money when nobody is looking

If you do not need the site visible at night, stop the instance:

- EC2 → Instances → select → **Instance state** → **Stop instance**

Stopped instances cost nothing for compute (you still pay the $2.40/mo
storage). **But the public address changes when you start it again**,
so you would have to send a new link. For a project being marked, the
simpler and safer choice is to leave it running — $18/month is well
inside your budget.

### 10.4 If a cost alert arrives

1. **Billing → Cost Explorer**, group by **Service**
2. Find the service that is not `EC2 - Other` or `Elastic Compute
   Cloud`
3. Common culprits and where to kill them:

| Service in the bill | Where to delete it |
|---|---|
| `EC2 - Other` showing a big number | VPC → **NAT Gateways** → delete |
| `Elastic Load Balancing` | EC2 → **Load Balancers** → delete |
| `Elastic Container Service for Kubernetes` | EKS → **Clusters** → delete |
| `Relational Database Service` | RDS → **Databases** → delete |

### 10.5 When the project is finished — delete everything

Leaving it running after you are marked will quietly drain the rest of
your credits.

1. EC2 → Instances → select → **Instance state** → **Terminate
   instance**
2. EC2 → **Elastic Block Store** → **Volumes** → delete any volume
   that says *available* (not *in-use*)
3. EC2 → **Elastic IPs** → release any that exist
4. Check **Cost Explorer** two days later and confirm daily cost is
   **$0.00**

---

## Part 11 — Normal maintenance

### Updating after you merge new code

On the server:

```bash
cd ~/Pakistan-AirWatch-AI
git pull
docker compose -f docker-compose.prod.yml up -d --build
```

### Deploying a newly promoted model

No rebuild needed — the model is mounted, not baked in. On your
laptop:

```bash
python -m src.models.registry export-production
scp -i ~/.ssh/airwatch-key.pem -r models/production \
    ubuntu@YOUR_IP:~/Pakistan-AirWatch-AI/models/
```

On the server:

```bash
docker compose -f docker-compose.prod.yml restart api
```

### Rolling back a bad model

```bash
python -m src.models.registry rollback
python -m src.models.registry export-production
# then copy and restart as above
```

### Looking at logs

```bash
docker compose -f docker-compose.prod.yml logs --tail=100 api
docker compose -f docker-compose.prod.yml logs --tail=50 web
```

### Optional — monitoring dashboards

These stay private, reachable only through an SSH tunnel, so there is
no login page exposed to the internet.

On the server:

```bash
cd ~/Pakistan-AirWatch-AI
echo "GRAFANA_PASSWORD=choose-something-long" >> .env
docker compose -f docker-compose.prod.yml --profile monitoring up -d
```

On your laptop:

```bash
ssh -i ~/.ssh/airwatch-key.pem -L 3001:localhost:3001 \
    -L 9090:localhost:9090 ubuntu@YOUR_IP
```

Leave that window open and visit `http://localhost:3001` in your
browser (user `admin`).

Running these two extra containers uses more of the 2 GB of memory.
Turn them off when you are done:

```bash
docker compose -f docker-compose.prod.yml --profile monitoring down
```

---

## Part 12 — When something goes wrong

| What you see | What it means | Fix |
|---|---|---|
| SSH hangs forever | Your home IP changed | Security group → SSH source → **My IP** |
| `Permission denied (publickey)` | Wrong key or wrong user | Use `ubuntu@`, and `chmod 400` the .pem |
| Browser spins, never loads | Security group has no HTTP rule | Add inbound **HTTP / 0.0.0.0/0** |
| Site worked, now dead after reboot | Containers did not restart | `docker compose -f docker-compose.prod.yml up -d` |
| `npm ci` killed during build | Out of memory | You skipped the swap step (6.1) |
| API log: `No local dataset` | Parquet missing | Redo 7.2 |
| API log: `Model not found` | Model folder missing or nested wrong | Must be `~/Pakistan-AirWatch-AI/models/production/model.pkl` |
| Dashboard loads, map stays empty | First-load fetch, or Open-Meteo rate limit | Wait 60s; then check `logs api` |
| `docker: permission denied` | Group change not applied | Log out of SSH and back in |

---

## What this deployment does not do

Stated plainly so nobody is surprised:

- **No HTTPS.** The site is `http://`, not `https://`. Browsers will
  label it *Not secure*. Fixing this needs a domain name, which costs
  money and takes a day to propagate. For a graded demonstration,
  HTTP on an IP address is normal.
- **One server, no redundancy.** If it reboots, the site is down for a
  minute. The Kubernetes manifests in `k8s/` demonstrate
  self-healing and scaling, but running them on AWS would cost about
  $73/month for the EKS control plane alone, so the demonstration
  stays on local minikube.
- **No auto-scaling.** One instance serves everyone. For a university
  demonstration this is correct; paying for an autoscaling group to
  serve a handful of visitors would be waste, not engineering.
