# 7. AWS deployment — the running service

Drop the captures listed below into this folder, then add them to the
table in [`../README.md`](../README.md).

The site itself is the primary evidence —
**http://54.253.19.131/** — but a live URL is only evidence for as
long as the instance exists, and the instance is deliberately
terminated once the project is marked. These captures are what remain
afterwards.

## Required

| Suggested filename | What it must show | Where |
|---|---|---|
| `live_dashboard.png` | The running site with the map populated | http://54.253.19.131/ |
| `ec2_instance_running.png` | The instance, state **Running**, 2/2 checks passed | EC2 → Instances, region **ap-southeast-2** |
| `security_group_rules.png` | Inbound rules: SSH restricted to one address, HTTP open | EC2 → Security Groups → `airwatch-sg` |
| `credits_balance.png` | Remaining account credits | Billing → Credits, or Settings Portal → Billing |

## Useful if you have them

| Suggested filename | What it shows |
|---|---|
| `instance_details.png` | `t4g.small`, 64-bit Arm, public IPv4, Availability Zone `ap-southeast-2b` |
| `containers_healthy.png` | `docker compose ps` — both containers `Up (healthy)` |
| `api_model_log.png` | `Model ready: pm25-forecaster v2 (xgboost) from local` in the API log |
| `cost_explorer.png` | Daily spend, if the account plan exposes Cost Explorer |

## Notes

* **Check the region before every capture.** The city name in the
  top-right bar must read *Sydney*. EC2 pages taken in another region
  show an empty list, which reads as a failed deployment rather than a
  misdirected console.
* `containers_healthy.png` and `api_model_log.png` are the pair worth
  taking. A screenshot of a web page shows that *something* is
  serving; the log line shows **which model** is serving, and that it
  is the version the quality gate approved rather than whatever
  happened to be on disk.
* **Redact your own IP address** in `security_group_rules.png` — the
  SSH source is your home address. The server's address is public by
  nature and needs no redaction.
* Billing pages are often unavailable on the AWS Free plan. If a page
  refuses, capture the credits balance and skip the rest; it is a plan
  limitation, not a missing step. See
  [`../../Documents/DEPLOYMENT.md`](../../Documents/DEPLOYMENT.md)
  Part 1.
