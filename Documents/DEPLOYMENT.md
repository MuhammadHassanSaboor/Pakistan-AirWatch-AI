# Deployment — AWS, step by step

**Written for someone who has never used AWS before.** Every click and
every command is written out. Do them in order and do not skip any,
because some steps exist only to stop you being charged.

> **Status: live.** Deployed 30 November 2026 at **http://54.253.19.131/**
> on a `t4g.small` in `ap-southeast-2` (Sydney). This guide has been
> walked end to end on a fresh account, and every trap noted in it is
> one that actually happened rather than one we anticipated.

Budget: **$100 of credits**, must last **at least 6 weeks**.
Planned spend: **$25-$35** depending on which region your account is
in (Part 2). The rest is your safety margin.

**This guide assumes the AWS Free plan** — the sign-up that hands you
$100 of credits and puts your resources inside a *project*. That plan
changes the money rules in your favour and is why Part 1 is shorter
than most AWS guides. Read Part 1.1 before anything else.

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

### 1.1 Which AWS account plan you have

Sign in at **https://console.aws.amazon.com** with the email you
signed up with.

New AWS accounts land on the **Free plan**. You can tell you are on it
if you were given **$100 in credits** at sign-up and the console talks
about a **project** and a **Settings Portal**. Both of those are real
AWS things on this plan — they are not another provider, and they are
not the same as the old-style AWS account most tutorials and older
guides describe. That difference is why several menus in those
tutorials do not exist for you.

**What the Free plan means for your money.** This is the important
part, and it is good news:

- **You cannot be charged by accident.** On the Free plan AWS does not
  bill you for overspending. When the credits run out, the account is
  **suspended** instead, and to carry on you would have to choose to
  upgrade to a Paid plan. Nothing can silently charge your card,
  because there is nothing to charge.
- **AWS emails you about the credit balance by itself.** You do not
  have to configure that. Periodic emails about your remaining credits
  and the approaching end of the plan are part of the plan.

**The two real dangers are not bills. They are deadlines:**

| Danger | What happens | What to do |
|---|---|---|
| The Free plan ends **6 months after you created the account**, or earlier if credits run out | The account is **suspended**: the site goes down and you lose access to your data | You need ~6 weeks. Fine — but check the date in 1.2 and make sure your submission is comfortably inside it |
| Joining an **AWS Organization**, or setting up **Control Tower** | Credits you earned expire **immediately** and you become ineligible for more | Never do either. Nothing in this guide needs them |

After a suspension AWS keeps your data for **90 days** and then
deletes the account permanently. So do not leave your only copy of
anything on this server — the repository and your laptop stay the real
home of the code, the model and the data.

> Sources for the rules above: AWS's Free Tier FAQ,
> https://aws.amazon.com/free/free-tier-faqs/ — worth a two-minute
> read, because it is the only page that describes this plan properly.

### 1.2 Confirm your credits exist

On the Free plan the credit balance is in the **Settings Portal**
(the page where you found your project details), under **Billing**.
On an older-style account it is **Billing and Cost Management** →
**Credits** instead.

The page states all of it at once: **Balance**, **Current plan**,
**Days remaining** with the end date, and **Credits remaining**.

Write down two things:

- your **credits remaining** — $100 at sign-up, and more if you have
  completed any of the activities AWS offers credit for
- the **date the plan ends**, shown next to *Days remaining*

Everything in this guide has to finish well before that date.

> On this account the page read **$120.00 remaining** and **182 days
> (30 May 2027)**, against a project that needs six weeks. That is the
> comfortable case, and it is worth confirming you are in it before
> you build anything.

Note what the Balance box says: *"No charges while on the free plan"*,
amount due **$0.00**. That is the guarantee in 1.1, in AWS's own
words, on your own account.

If you see no credits at all, stop and sort that out first: without
them you are either on a Paid plan and spending real money, or the
account is not fully set up.

If you see no credits at all, stop and sort that out first: without
them you are either on a Paid plan and spending real money, or the
account is not fully set up.

### 1.3 Billing alerts — try, but do not get stuck here

Most AWS guides, including an earlier version of this one, tell you to
turn on billing alerts at
`https://console.aws.amazon.com/billing/home#/preferences` and then
build budgets in **AWS Budgets**.

**The two differ, and only one of them is a problem.**

- **AWS Budgets works.** Create the budgets in 1.6 — we did, and they
  sit there reporting `OK` against a $25 and a $5 threshold.
- **The billing-preferences tick boxes may not.** This page can report
  that the feature is not part of your plan. That is expected, it is
  not a mistake you made, and there is nothing to fix.

What to do:

1. Try the page once. If the **Alert preferences** box is there, tick
   **Receive AWS Free Tier alerts** and **Receive CloudWatch billing
   alerts**, add your email, and save.
2. If it is unavailable, **skip it and move on.** You are not
   unprotected — see 1.4.

A couple of things worth knowing if you do go looking:

- **Billing preferences** (the tick boxes) and **Payment
  preferences** (card details) are different pages with similar
  names.
- Billing is visible only to the **root user** — the email and
  password you signed up with, not an extra IAM user you created.
- The top search bar is more reliable than the menus: type
  `billing preferences` into it. Use that trick whenever a menu path
  in this guide does not match your screen.

### 1.4 Your actual safety net on the Free plan

Set the budgets up in 1.6 — they work on this plan. But understand
that they are the *fourth* layer, not the first. These three protect
you whether or not you ever configure anything:

1. **A hard ceiling.** Credits are the ceiling. When they run out the
   account is suspended, not billed (1.1). The worst realistic outcome
   is your site going offline — never a bill.
2. **Automatic emails.** AWS emails you about your remaining credit
   balance and about the end of the plan period on its own.
3. **A predictable, fixed spend.** This is the one that really
   matters, and it is the reason this guide is so insistent about
   Part 0. One `t4g.small` instance plus one 30 GB disk costs a fixed
   amount per hour whether nobody visits or a thousand people do. You
   cannot accidentally run up a variable bill, because nothing here
   charges per request. **The only way to overspend is to create
   something expensive that this guide did not ask for** — a NAT
   Gateway, a Load Balancer, an EKS cluster or a database. That is
   what Part 0 is protecting you from, and no alert protects you
   better than simply not clicking those.

### 1.5 Your weekly five-minute check

Put a reminder in your phone for **once a week**:

1. Open the **Settings Portal → Billing** (or **Billing and Cost
   Management → Credits**) and read the remaining balance
2. Compare it against Part 10.1 — roughly **$4-$6 of credit per
   week** is normal for this setup
3. If a week burned noticeably more than that, go to Part 10.4 and
   find out what is running

A budget emails you when a threshold is crossed. This weekly glance
tells you the thing a budget cannot: how much of your *credit* is
left, which is the number that actually decides whether your site is
still up in six weeks.

### 1.6 Create the budgets

**Budgets** → **Create budget** → **Customize (advanced)** →
**Cost budget**:

- Name `airwatch-monthly`, **Monthly**, **Recurring**, **Fixed**,
  amount **`25`**
- Add three alert thresholds: **50% Actual**, **80% Actual**, and
  **100% Forecasted** — all emailing you

Then repeat it once more as a **tripwire**: name `airwatch-tripwire`,
amount **`5`**, one alert at **100% Actual**. It is meant to fire
early in normal running, which is how you find out your alert emails
actually arrive. An alert you have never seen work is not protection.

The *Forecasted* one is the valuable one: it warns you based on where
your spending is heading, so you hear about a mistake within hours
rather than at the end of the month.

Then confirm the **AWS Notification** subscription email in your
inbox. Unconfirmed alerts never arrive, which is the most common
reason people think their alerts work when they do not.

---

## Part 2 — Your region

A region is the city your server physically lives in. Every region
runs the same AWS, at slightly different prices and distances.

### 2.1 Find out which region you are in

**On the Free plan, AWS picks your region for you at sign-up, and you
may not be able to change it.** The familiar region dropdown that
every tutorial points at — the city name in the top-right black bar —
is part of the older-style console and may be missing or fixed for
you. If so, that is the plan working as designed, not something you
have set up wrongly.

Where to look, easiest first:

1. **Settings Portal → your project → additional info.** The region is
   listed there, like `Asia Pacific (Sydney) ap-southeast-2`.
2. **EC2 → Instances → your instance → Networking tab.** The
   **Availability Zone** is the region plus a letter: `ap-southeast-2b`
   means Sydney, `ap-south-1a` means Mumbai.
3. **The URL.** Once you are inside a service, the address bar
   usually contains the region code, like
   `ap-southeast-2.console.aws.amazon.com`.
4. **The dropdown, if you have one.** Note that it is hidden on every
   billing and account page, because billing is global and belongs to
   no region. You have to be inside a service like EC2 to see it. On a
   narrow window it shrinks to a globe icon or disappears entirely —
   maximise the window or zoom out with `Ctrl` + `-`.

Write your region code down. Two things depend on it:

- **Key pairs and servers are per-region.** A key made in one region
  cannot open a server in another, and a server in one region is
  completely invisible while the console is pointed at a different
  one. "My server disappeared" is almost always this.
- **Prices differ by region** — see 2.3.

### 2.2 Whichever region you have is fine. Use it.

There is nothing wrong, unsupported or against the rules about any
commercial AWS region. Sydney, Mumbai, Virginia — same services, same
console, same instance types, and your credits apply across regions.
A project deployed in Sydney is as valid as one deployed anywhere
else, and nobody marking your work will know or care.

**So do not spend time trying to move.** If your region is already
chosen and the dropdown will not let you change it, carry straight on
to Part 3.

### 2.3 What the region actually costs you

Two things vary, and neither is a reason to stop:

| | Mumbai `ap-south-1` | Sydney `ap-southeast-2` |
|---|---|---|
| `t4g.small` per hour | ~$0.011 | ~$0.021 |
| Per month | ~$8 | ~$15 |
| Round trip from Pakistan | ~30-50 ms | ~250+ ms |

So Sydney costs roughly **$10-12 more over six weeks** than Mumbai,
and every click on the dashboard takes about a fifth of a second
longer to come back. Out of $100 of credits, and for a project being
marked, neither is close to a problem: the full six-week cost in
Sydney is about **$33** (Part 10.1), leaving you around **$67** spare.

> Prices change and vary by operating system. The numbers above are
> approximate, from third-party price trackers rather than AWS's own
> page. Check the AWS Pricing Calculator if you want exact figures —
> but for deciding whether to carry on, the answer is yes either way.

### 2.4 Only if you can change region, and want to

If you do have a working region dropdown, **nothing has been
installed yet**, and you would rather be in Mumbai for the speed, it
is a 15-minute redo:

1. Point the dropdown at the region your current server is in
2. **Instances** → tick it → **Instance state** → **Terminate**
3. **Elastic Block Store → Volumes** → delete any volume left in the
   `available` state. A terminated instance usually takes its volume
   with it, but check — an orphan volume keeps charging
4. Point the dropdown at **Asia Pacific (Mumbai) ap-south-1** and redo
   Part 3 and Part 4 there

You must create a **new** `airwatch-key` in the new region; the old
`.pem` will not work. Delete the old file so you cannot confuse them.

**Do not do this once Part 7 is done.** Past that point you would be
re-uploading the model and dataset to save a few dollars, which is not
worth your time.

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
| 1 | **SSH** | **Custom** | your IPv4 address + `/32` | only you can log in |
| 2 | **HTTP** | **Anywhere** | `0.0.0.0/0` | the public can see the site |

Click **Add security group rule** to add the second one.

For rule 1, get your address from **https://checkip.amazonaws.com**
and type it in with `/32` on the end, like `137.59.228.14/32`.

> **Ignore the My IP button**, tempting as it is. It copies whichever
> address kind your *browser* used, which on most Pakistani networks
> is IPv6 — something like `2400:adc5::/32`. `ssh` arrives over IPv4,
> so the rule then blocks the only address you use, and you get a
> timeout that looks identical to having no rule at all. Section 5.2
> explains this; typing the IPv4 address by hand avoids it.

> **Do not set SSH to Anywhere.** A server with SSH open to the whole
> internet is attacked within minutes. When your home address changes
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
`13.233.x.x` or `54.253.x.x`). You will use it many times. Call it
`YOUR_IP` below.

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
3. **Edit inbound rules** → on the SSH row, set Source type to
   **Custom** and type your address followed by `/32`, for example
   `137.59.228.14/32` → **Save rules**
4. The change takes effect in a second or two. Try `ssh` again.

> Each time you come back to the server after a few days, expect to
> redo this one step. It is normal, not a mistake.

**The "My IP" trap: addresses come in two kinds.**

Do not use the **My IP** button in Pakistan. There are two kinds of
internet address, and mixing them up produces a timeout that looks
exactly like a missing rule:

| Kind | Looks like | Used by |
|---|---|---|
| **IPv4** | `137.59.228.14` — four numbers | `ssh` from your laptop |
| **IPv6** | `2400:adc5::` — letters and colons | often your browser |

**My IP** fills in whichever kind *your browser* happened to use. On
most Pakistani mobile and home networks the browser connects over
IPv6, so the rule is saved as something like `2400:adc5::/32` — while
`ssh` is still arriving over IPv4. The rule then protects the server
from the only address you actually use.

**If the source in your SSH row contains colons, that is your bug.**

Fixing it needs one more trick, because AWS will not let you edit an
IPv6 rule into an IPv4 one. Typing the right address over the wrong
one gets you:

> *You may not specify an IPv4 CIDR for an existing IPv6 CIDR rule.*

So delete and recreate rather than edit:

1. **Edit inbound rules** → click **Delete** on the SSH row. Leave the
   HTTP row alone.
2. Click **Add rule**
3. **Type** → **SSH** (protocol TCP and port 22 fill themselves in)
4. **Source type** → **Custom**
5. In the source box type your IPv4 address from
   `checkip.amazonaws.com` with `/32` on the end, then press **Enter**
6. Check it became a **blue chip**. Loose text in the box is not a
   value, and saving gives *"CIDR block, a security group ID or a
   prefix list has to be specified"*
7. **Save rules**

You should end up with exactly two rules: SSH on 22 from your
address, HTTP on 80 from `0.0.0.0/0`.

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
  weeks — but it is weaker than a single address, and you will see
  failed login attempts in the logs. Narrow it back to your own
  IPv4 address with `/32` once you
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

### 7.2 Copy the model (on your LAPTOP)

Open a **new** Git Bash window — this runs on your laptop, not the
server. Leave the server window alone.

```bash
cd "c:/Users/hp/Dropbox/PC (2)/Desktop/One Drive Folder/OneDrive/Projects/Pakistan-AirWatch-AI"

scp -i ~/.ssh/airwatch-key.pem -r \
    models/production \
    ubuntu@YOUR_IP:~/Pakistan-AirWatch-AI/models/
```

About 14 MB, under a minute.

**Why copy instead of `dvc pull`:** `dvc pull` would need your DagsHub
token stored on a public server. Copying the files keeps the server
free of credentials entirely, which matters because this repository is
public.

### 7.3 Copy the fallback data — a slice, not the whole table

Do **not** send `data/raw/airquality_hourly.parquet` as it stands. It
is 89 MB, and on a home connection to a server on the far side of the
world that transfer routinely dies part-way with `lost connection`.

You do not need it in full. The API reads that file in exactly one
place — `_load_historical(days=10)` in `src/serving/live_features.py`,
the fallback the dashboard uses when the free Open-Meteo quota runs
out — and it only ever looks at the **last ten days**. Sending the
other 37,600 hours costs you the upload, and costs the server memory
every time the fallback loads, because the whole file is read before
it is filtered.

So cut a slice first, **on your laptop**:

```bash
conda activate airwatch
python -m scripts.make_deploy_slice --out /tmp/airquality_hourly.parquet
```

It prints the row count, the window and the size — about **2 MB** for
45 days, all 108 cities, identical columns. Then send that:

```bash
scp -i ~/.ssh/airwatch-key.pem \
    /tmp/airquality_hourly.parquet \
    ubuntu@YOUR_IP:~/Pakistan-AirWatch-AI/data/raw/
```

Seconds rather than minutes, and nothing to resume.

> **Git Bash path warning.** Write laptop paths in the `/c/Users/...`
> form, never `C:/Users/...`. `scp` reads anything before a colon as a
> machine name, so `C:/Users/...` makes it try to contact a computer
> called `C`.

The full dataset stays on your laptop and in DVC. Nothing is lost, and
training is unaffected — the server never trains.

### 7.4 Check they arrived (on the server)

```bash
ls -lh ~/Pakistan-AirWatch-AI/models/production/model.pkl
ls -lh ~/Pakistan-AirWatch-AI/data/raw/airquality_hourly.parquet
```

Both must exist: the model about **6.9M**, the data slice about
**2.1M**.

> **If a transfer dies part-way**, `scp` leaves a truncated file behind
> rather than deleting it, and a truncated parquet fails at read time
> with a confusing error rather than at copy time. Always check the
> size here, and just re-run the `scp` if it looks wrong — it
> overwrites.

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

Use the column for your region from Part 2.1.

| Item | Mumbai, 6 weeks | Sydney, 6 weeks |
|---|---|---|
| t4g.small instance | ~$12 | ~$23 |
| 30 GB gp3 storage | ~$3.60 | ~$4.30 |
| Public IPv4 address | ~$5.40 | ~$5.40 |
| Data transfer out | $0 (100 GB/month free) | $0 |
| **Total** | **~$21** | **~$33** |

Against $100 of credits that leaves **$67-$79 spare** — so even the
more expensive region has roughly three times the headroom you need.
Per day that is about **$0.50** in Mumbai and **$0.80** in Sydney.

Note the shape of this bill: **it is the same every day no matter how
many people use the site.** Nothing in this stack charges per request
or per visitor. A day that costs noticeably more than the figures
above does not mean your site got popular — it means something extra
is running.

### 10.2 Check your spending every few days

On the Free plan, read the **remaining credit balance** in the
**Settings Portal → Billing**. Older-style accounts have **Billing
and Cost Management → Cost Explorer** with a *Daily* view, which is
more detailed if you have it.

Either way, the number to carry in your head is **$4-$6 of credit per
week**. If a week burned much more than that, something is running
that should not be — go to Part 10.4.

> If **Cost Explorer** is not available on your plan, the credit
> balance is enough. You are watching a single fixed-price server, so
> the balance dropping faster than expected is the only signal you
> need.

### 10.3 Saving money when nobody is looking

If you do not need the site visible at night, stop the instance:

- EC2 → Instances → select → **Instance state** → **Stop instance**

Stopped instances cost nothing for compute (you still pay the few
dollars a month for storage). **But the public address changes when
you start it again**, so you would have to send a new link, and a
marker who opens an old link sees nothing. For a project being marked
that risk is worse than the saving: leave it running. Part 10.1 shows
the full six weeks costs a third of your credits at most.

### 10.4 If your credits are draining too fast

The trigger is either a cost alert, if your plan gives you them, or
your weekly check in 1.5 showing more than about $6 of credit gone in
a week.

Work out what is running. **EC2 → Instances**, with the region
dropdown set to your region, should show **exactly one** instance. If
you have ever switched regions while experimenting, check the other
regions too — a forgotten instance in another region keeps charging
and is invisible from this one.

If you have **Cost Explorer**, it names the culprit directly:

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
docker compose -f docker-compose.prod.yml \
               -f docker-compose.monitoring.yml up -d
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
docker compose -f docker-compose.prod.yml \
               -f docker-compose.monitoring.yml down
```

---

## Part 12 — When something goes wrong

| What you see | What it means | Fix |
|---|---|---|
| SSH hangs forever | Your address changed, or the rule holds an IPv6 address | Security group → SSH source → **Custom** → your IPv4 from checkip.amazonaws.com + `/32` (see 5.2) |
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
