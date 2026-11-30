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

The reliable way to reach this page is to paste the address straight
into the browser, because AWS keeps moving and renaming the billing
menus:

> **https://console.aws.amazon.com/billing/home#/preferences**

Then:

1. Find the **Alert preferences** box and click **Edit**
2. Tick **Receive AWS Free Tier alerts**
3. Tick **Receive CloudWatch billing alerts**
4. Put your email in the box
5. **Save preferences**

**If you cannot find it, or the page says you have no permission:**

- Two separate things have similar names. The left menu has
  **Billing preferences** (this page, with the tick boxes) and also
  **Payment preferences** (card details). You want the first one.
- On some newer accounts the tick boxes live under
  **Preferences and settings → Billing preferences** instead of a
  top-level menu entry. Same page, one level deeper.
- The top search bar always works: click it, type `billing
  preferences`, and open the result. Use this whenever a menu
  path in this guide does not match what you see.
- Billing is only visible to the **root user** — the email and
  password you signed up with. If you made an extra IAM user, log out
  and log back in as the root user.

**Does it matter if you skip this?** Only a little. These two tick
boxes are the old, coarse warnings. The budgets in 1.4 and 1.5 are
what actually protect you, and they work whether or not you managed
to tick these. So if this page is fighting you, move on to 1.4 and
come back later.

> **Note for Part 2:** every billing page is *global* — it is not tied
> to any one city. That is why there is **no region dropdown** while
> you are in here. If you are hunting for the region selector, you
> have to leave billing first. See Part 2.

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

1. **First leave the billing pages.** Click the search bar at the
   top, type **EC2**, and open it. The region dropdown is hidden on
   billing and account pages, because billing is global and belongs
   to no region. This is the single most common reason people cannot
   find it.
2. Now look at the **top right of the black bar**, just to the *left*
   of your account name. There is a city name there — probably
   *N. Virginia* or *Ohio*. That **is** the dropdown, even though it
   does not look like a button. Click the city name.
3. A long list of regions opens. Choose
   **Asia Pacific (Mumbai) ap-south-1**.

> If your browser window is narrow the city name collapses to a small
> globe icon, or hides completely. Maximise the window, or zoom out
> with `Ctrl` + `-`, and it reappears.

Why Mumbai: it is the closest region to Pakistan, so the dashboard
loads noticeably faster for you and your teacher. It costs a little
more than Virginia — around a dollar or two over six weeks — which is
worth it.

> **From now on, always check this dropdown says Mumbai before you do
> anything.** Resources are invisible from other regions, and the most
> common beginner panic is "my server disappeared" when it is simply
> in a different region.

### 2.1 If you already launched a server in the wrong region

Easy to fix, and worth fixing, as long as you have not yet copied the
model and data onto it. Nothing below Part 4 has happened yet, so
there is nothing to lose.

1. Switch the dropdown to the region the server is actually in
2. **Instances** → tick it → **Instance state** → **Terminate**
3. **Elastic Block Store → Volumes** → delete any volume left behind
   in the `available` state (a terminated instance normally takes its
   volume with it, but check — an orphan volume keeps charging)
4. Switch the dropdown to **Mumbai** and redo Part 3 and Part 4 there

The key pair is also per-region, so you must create a **new**
`airwatch-key` in Mumbai. The old `.pem` file will not work on the
new server. Delete the old one so you do not confuse the two.

How to tell which region a running server is in, from its public IP
address: the first number is a strong hint, but the certain way is
the **Networking** tab of the instance — it shows the Availability
Zone, like `ap-south-1a` (Mumbai) or `ap-southeast-2b` (Sydney).

**Is it worth redoing?** For Mumbai versus a far-away region, yes:
the dashboard round trip from Pakistan to Mumbai is roughly 30 ms
against 250 ms or more to Sydney or Virginia, the whole page feels
slow, and the far regions also cost a bit more per hour. Redoing it
costs you fifteen minutes and a few cents.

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

### 5.1 When it fails

Read the exact error. The three failures look alike on screen but
have nothing to do with each other.

| What you see | What it means | Go to |
|---|---|---|
| `Connection timed out` | your packets never arrived; something is dropping them silently | 5.2 |
| `Connection refused` | you reached the machine, but nothing is listening on port 22 | 5.3 |
| `UNPROTECTED PRIVATE KEY FILE` | the key file's permissions are too open | 5.4 |
| `Permission denied (publickey)` | wrong key, or wrong username | 5.5 |

### 5.2 `Connection timed out`

A timeout is almost always the firewall. Work through these **in
order** and stop when it connects.

**a. Is the security group actually allowing you in?**

This is the cause nine times out of ten.

1. EC2 → **Instances** → click your instance
2. **Security** tab → click the security group (`airwatch-sg`)
3. Look at **Inbound rules**. You need a row that is literally:
   type **SSH**, port **22**, source **`<something>/32`** or
   `0.0.0.0/0`
4. If there is no SSH row at all, that is your answer — it was never
   added, or it was added as an *outbound* rule by mistake

**b. Has your home IP address changed?**

"My IP" writes down your address at the moment you clicked it. Home
internet in Pakistan usually hands out a new address every time the
router reconnects, so a rule written yesterday is often already
wrong — and a wrong IP times out in exactly the same way as no rule
at all.

1. Check what your address is **now**: open
   **https://checkip.amazonaws.com** in your browser
2. Compare it with the number in the SSH rule. Different? That is it.
3. **Edit inbound rules** → on the SSH row set Source type back to
   **My IP** (it refills with the new address) → **Save rules**
4. The change takes effect in a second or two. Try `ssh` again.

> Each time you come back to the server after a few days, expect to
> redo this one step. It is normal, not a mistake.

**c. Are you looking at the right region, and the right address?**

- The region dropdown (top right) must show the region the server is
  in. If it shows a different city you are looking at a different,
  empty account view.
- Use the **Public IPv4 address**, not the Private one. A private
  address starts with `172.31.`, `10.` or `192.168.` and will never
  work from your laptop.
- The public address **changes** every time you stop and start the
  instance. If you stopped it, go read the new one.

**d. Is the instance really running?**

**Instance state** must say *Running* and **Status checks** must say
*2/2 checks passed*. Right after a launch, `3/3` or `2/2` takes about
two minutes. SSH refuses to work before the first boot finishes.

**e. Is your own network blocking outbound port 22?**

University and office networks, and a few mobile carriers, block
port 22 going out. Everything above can be perfect and it will still
time out. Test it from **PowerShell** (not Git Bash):

```powershell
Test-NetConnection -ComputerName YOUR_IP -Port 22
```

`TcpTestSucceeded : False` while the security group is definitely
correct means your network is the blocker. Two ways round it:

- **Switch networks** — a mobile hotspot is the quickest test, and
  usually just works.
- **Use the browser instead** — see 5.6. This needs no port 22 from
  your laptop at all.

### 5.3 `Connection refused`

You reached the machine and it actively said no. Usually this means
the server is still booting — wait two minutes and retry. If it keeps
happening, the instance has a problem: EC2 → **Instances** → select
it → **Actions** → **Monitor and troubleshoot** → **Get system log**,
and read the last twenty lines.

### 5.4 `UNPROTECTED PRIVATE KEY FILE`

SSH refuses a key that other accounts on your computer could read.
On Windows, `chmod 400` in Git Bash often does nothing, because
Windows file permissions are not Unix ones. Fix it properly in
**PowerShell**:

```powershell
cd $env:USERPROFILE\.ssh
icacls airwatch-key.pem /inheritance:r
icacls airwatch-key.pem /grant:r "$($env:USERNAME):(R)"
```

The first line removes every inherited permission; the second gives
read access to you alone. Then try `ssh` again.

### 5.5 `Permission denied (publickey)`

- The **username** must be `ubuntu`. Not `root`, not `admin`, not
  `ec2-user` — those are for other operating systems.
- The key must be the one you selected in step 4.4. Key pairs are
  **per region**, so a key made in one region cannot open a server in
  another.
- If you downloaded the key more than once, you may have
  `airwatch-key (1).pem`. Only the original works.

### 5.6 The fallback that always works: log in from the browser

If port 22 is blocked on your side, AWS can connect for you. Your
browser talks to AWS on port 443, which nothing blocks, and AWS opens
the SSH session from its end.

1. Add one inbound rule to `airwatch-sg`: type **SSH**, source
   **Anywhere** `0.0.0.0/0`
2. EC2 → **Instances** → tick your instance → **Connect**
3. Tab: **EC2 Instance Connect** → User name `ubuntu` → **Connect**
4. A black terminal opens in the browser tab. Every command in
   Part 6 onward works here, typed or pasted.

Two honest caveats:

- Opening SSH to `0.0.0.0/0` means the whole internet can *attempt*
  to log in. They cannot get in without your private key, and Ubuntu
  disables password logins by default, so this is survivable for six
  weeks — but it is weaker than *My IP*, and you will see failed
  login attempts in the logs. Narrow it back to **My IP** once you
  are on a network that allows port 22.
- The browser terminal cannot receive files. Part 7 copies the model
  and dataset with `scp`, which **does** need port 22 from your
  laptop. If you are stuck in the browser, use the mobile-hotspot
  trick for that one step, or push those two files to a cloud link
  and `curl` them down on the server.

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
