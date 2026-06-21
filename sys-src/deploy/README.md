# CI/CD Pipeline and Server Configuration

CI/CD strategy:
```
pull_request:
  lint + tests + build check

push to main:
  lint + tests + build + push images

workflow_dispatch / release:
  deploy production after approval
```

# Server Configuration

## SSH Access
The server has three users:
- `deploy` for the deployment only with no password. It is used by the github actions.
- `bcn-admin` with sudo access for administrative tasks.
- `root` for initial setup (root access is restricted).

Each user has a unique ssh key pair.
One of the ssh public keys for the deploy user is added to the github repository secrets.
The connection is established via ssh in the git actions workflow.

In the beginning, we only allowed ssh access via IPv6.
Standard GitHub-hosted runners still should not be treated as reliably IPv6-capable for SSH deployment.
GitHub documents that Ubuntu/Windows hosted runners are hosted in Azure, use dynamic IP ranges,
and recommends larger runners with static IP ranges or self-hosted runners when networking control matters.
It does not document standard hosted runners as having guaranteed outbound IPv6 connectivity.
So we needed to allow IPv4 as well.
https://docs.github.com/en/actions/reference/runners/github-hosted-runners

## Firewall and SSH Hardening
The server is configured to only allow access via ssh with public key authentication.
To enforce this we use the following sshd_config stored at `/etc/ssh/sshd_config.d/99-hardening.conf`:

```
PermitRootLogin no
PasswordAuthentication no
PubkeyAuthentication yes
AddressFamily any
Port 22
```

These commands are used to check whether the SSH server config is valid
and to reload the SSH service configuration without fully stopping the SSH server.
```
sshd -t
systemctl reload ssh
```

To restrict access even further, we also use a firewall.
```
ufw allow OpenSSH
ufw allow 443/tcp
ufw enable
ufw status verbose
```

```
Status: active
Logging: on (low)
Default: deny (incoming), allow (outgoing), deny (routed)
New profiles: skip
```

| To                                                      | Action     | From            |
| ------------------------------------------------------- | ---------- | --------------- |
| `443/tcp`                                               | `ALLOW IN` | `Anywhere`      |
| `443/udp`                                               | `ALLOW IN` | `Anywhere`      |
| `22/tcp (OpenSSH)`                                      | `ALLOW IN` | `Anywhere`      |
| `2a01:4f8:1c19:b49a:c9ec:47aa:2e56:f840 22/tcp on eth0` | `ALLOW IN` | `Anywhere (v6)` |
| `22/tcp (OpenSSH (v6))`                                 | `ALLOW IN` | `Anywhere (v6)` |
| `443/tcp (v6)`                                          | `ALLOW IN` | `Anywhere (v6)` |

## Docker
The server had docker pre-installed.
Another reason we have a extra deploy user with limited access is that the `docker` group grants root-level privileges.
The Docker daemon runs as root and users with Docker socket access can effectively control the host.
https://docs.docker.com/engine/install/linux-postinstall

The only docker commands that the deploy user is allowed to run are in the `deploy-musicspace` script.

We build and push our images via github actions to the github container registry GHCR.
A personal access token PAT (classic) is required to authenticate with the GHCR.
```
echo "YOUR_GHCR_READ_TOKEN" | sudo docker login ghcr.io -u YOUR_GITHUB_USERNAME --password-stdin
```

## App setup
Because Docker only runs with root permissions, we need to be careful with the permissions of the app directory.
For convenience, we use the octal notation for the permissions, they can also be used by multiple commands.
They usually consist of three numbers for user (owner), group and other.
The numbers are mapped to the following permissions:
```
0 == --- == no access
1 == --x == execute
2 == -w- == write
3 == -wx == write / execute
4 == r-- == read
5 == r-x == read / execute
6 == rw- == read / write
7 == rwx == read / write / execute
```

e.g `755`
```
owner: read + write + execute
group: read + execute
others: read + execute
```
See https://www.cyberciti.biz/faq/linux-unix-permissions-for-user-group-and-other/

### Used directories and files
| Path                                |    Owner |    Group | Permissions |
|-------------------------------------|---------:|---------:|------------:|
| `/home/deploy/musicspace-upload`    | `deploy` | `deploy` |       `755` |
| `/opt/musicspace`                   |   `root` |   `root` |       `755` |
| `/opt/musicspace/.env`              |   `root` |   `root` |       `600` |
| `/opt/musicspace/r2.env`            |   `root` |   `root` |       `600` |
| `/usr/local/bin/deploy-musicspace`  |   `root` |   `root` |       `755` |
| `/var/log/musicspace`               |   `root` |   `root` |       `755` |
| `/var/log/musicspace/deploy.log`    |   `root` |   `root` |       `644` |
| `/var/log/musicspace/deploy.status` |   `root` |   `root` |       `644` |
| `/etc/sudoers.d/deploy-musicspace`  |   `root` |   `root` |       `640` |

Upload directory:
```
sudo mkdir -p /home/deploy/musicspace-upload
sudo chown deploy:deploy /home/deploy/musicspace-upload
sudo chmod 755 /home/deploy/musicspace-upload
```

App directory:
```
sudo mkdir -p /opt/musicspace
sudo chown root:root /opt/musicspace
sudo chmod 755 /opt/musicspace
```

.env file:
```
sudo nano /opt/musicspace/.env
sudo chown root:root /opt/musicspace/.env
sudo chmod 600 /opt/musicspace/.env
```

Deployment script:
```
sudo nano /usr/local/bin/deploy-musicspace
sudo chown root:root /usr/local/bin/deploy-musicspace
sudo chmod 755 /usr/local/bin/deploy-musicspace
```

Sudo access for deploy user:
```
sudo visudo -f /etc/sudoers.d/deploy
deploy ALL=(root) NOPASSWD: /usr/bin/systemd-run --no-block --collect --unit=musicspace-deploy /usr/local/bin/deploy-musicspace
```

check sudo access for deploy user:
```
sudo -l -U deploy
```

# Deployment

The `sys-src/deploy/deploy-musicspace` script is a copy from the hetzner server that is called by the github action: `.github/workflows/deploy-production-vps.yml`.
It needs to be updated manually via ssh on the server and is located at `/usr/local/bin/deploy-musicspace`

`systemd-run --no-block` starts the deploy script as a transient systemd service and returns as soon as systemd accepts the job.
This keeps the GitHub runner from staying busy during a long deployment, but it also means the workflow only knows that the deploy was started.
If `/usr/local/bin/deploy-musicspace` fails later, the workflow will not automatically fail unless it waits for the unit or checks the result after the unit finishes.

The deploy script writes to stdout/stderr, so systemd stores the output in journald automatically.
The script also appends the same output to `/var/log/musicspace/deploy.log` and writes the latest result to `/var/log/musicspace/deploy.status`.

Use these commands on the server to inspect a currently running unit:
```
sudo systemctl status musicspace-deploy.service
sudo journalctl -u musicspace-deploy.service -n 200 --no-pager
sudo journalctl -u musicspace-deploy.service -f
```

Use these commands to inspect the persistent deploy log and latest result:
```
cat /var/log/musicspace/deploy.status
tail -n 200 /var/log/musicspace/deploy.log
tail -f /var/log/musicspace/deploy.log
```

Result interpretation:
- `exit_status=0` means the script completed successfully.
- `exit_status=running` means the deployment is still running.
- Any other `exit_status` means the script failed with that exit code.
- `ActiveState=active` means the deployment is still running.

The detached deployment step itself should be treated as "deployment started", not "deployment succeeded".


